import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException, HTTPSConnection

from pydantic import BaseModel, ValidationError

from app.api.report.schemas import Client, CrmLead, ErpClient, Report, Source, SourcePage, Stats

UPSTREAM_HOST = "test.ooobs.ru"
HTTP_TIMEOUT = 5
MAX_PAGE_BYTES = 2 * 1024 * 1024
SHARED_CONTACT_THRESHOLD = 3
MIN_CLIENT_AMOUNT = 200


class UpstreamError(Exception):
    """Источник не вернул полную выгрузку по ожидаемому контракту."""


def fetch_page(source: Source, page: int, token: str) -> bytes:
    """Читает страницу по HTTPS с проверкой сертификата и без редиректов."""
    connection = HTTPSConnection(UPSTREAM_HOST, timeout=HTTP_TIMEOUT)
    try:
        connection.request("GET", f"/api/v3/{source}?page={page}", headers={"X-Auth-Token": token})
        with connection.getresponse() as response:
            if response.status != 200:
                raise UpstreamError("Unexpected upstream HTTP status")
            body = response.read(MAX_PAGE_BYTES + 1)
            if len(body) > MAX_PAGE_BYTES:
                raise UpstreamError("Upstream page exceeds the size limit")
            return body
    except (OSError, HTTPException) as exc:
        raise UpstreamError("Upstream connection failed") from exc
    finally:
        connection.close()


def _fetch_all[Item: BaseModel](
    source: Source, schema: type[SourcePage[Item]], read_page: Callable[[Source, int], bytes]
) -> list[Item]:
    def load(page: int) -> SourcePage[Item]:
        try:
            payload = schema.model_validate_json(read_page(source, page))
        except ValidationError as exc:
            raise UpstreamError("Invalid upstream page") from exc
        if payload.page != page:
            raise UpstreamError("Unexpected upstream page number")
        return payload

    first = load(1)
    items = list(first.items)
    for number in range(2, first.total_pages + 1):
        page = load(number)
        if page.total_pages != first.total_pages:
            raise UpstreamError("Upstream pagination changed during fetch")
        items.extend(page.items)
    return items


def _phones(values: Iterable[str | None]) -> set[str]:
    result: set[str] = set()
    for value in values:
        if value is None or not re.fullmatch(r"\s*\+?[0-9\s().-]+", value):
            continue
        digits = re.sub(r"[^0-9]", "", value)
        if len(digits) == 10 and not value.strip().startswith("+"):
            result.add(f"+7{digits}")
        elif len(digits) == 11 and (
            digits.startswith("7") or (digits.startswith("8") and not value.strip().startswith("+"))
        ):
            result.add(f"+7{digits[1:]}")
    return result


def _emails(values: Iterable[str | None]) -> set[str]:
    normalized = (value.strip().lower() for value in values if value is not None)
    return {
        value for value in normalized if re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value)
    }


@dataclass(frozen=True)
class _Record:
    source: Source
    name: str
    phones: set[str]
    emails: set[str]
    amount: int
    updated: datetime


class _Components:
    def __init__(self, size: int) -> None:
        self.parents = list(range(size))
        self.sizes = [1] * size

    def root(self, index: int) -> int:
        while self.parents[index] != index:
            self.parents[index] = self.parents[self.parents[index]]
            index = self.parents[index]
        return index

    def connect(self, indices: list[int]) -> None:
        group = self.root(indices[0])
        for index in indices[1:]:
            other = self.root(index)
            if other == group:
                continue
            if self.sizes[group] < self.sizes[other]:
                group, other = other, group
            self.parents[other] = group
            self.sizes[group] += self.sizes[other]


def _merge(records: list[_Record]) -> list[Client]:
    by_contact: dict[str, list[int]] = defaultdict(list)
    for index, record in enumerate(records):
        for contact in record.phones | record.emails:
            by_contact[contact].append(index)

    components = _Components(len(records))
    candidates: list[tuple[str, list[int]]] = []
    for contact, indices in by_contact.items():
        if len(indices) >= SHARED_CONTACT_THRESHOLD:
            candidates.append((contact, indices))
        else:
            components.connect(indices)

    # Частые контакты оцениваем по одной и той же базе независимых связей:
    # уже связанные дубли не считаются отдельными людьми.
    shared = {
        contact
        for contact, indices in candidates
        if len({components.root(index) for index in indices}) >= SHARED_CONTACT_THRESHOLD
    }
    for contact, indices in candidates:
        if contact not in shared:
            components.connect(indices)

    groups: dict[int, list[_Record]] = defaultdict(list)
    for index, record in enumerate(records):
        groups[components.root(index)].append(record)

    clients: list[Client] = []
    for group in groups.values():
        newest = max(group, key=lambda record: record.updated)
        clients.append(
            Client(
                name=newest.name,
                phones=sorted({phone for record in group for phone in record.phones} - shared),
                emails=sorted({email for record in group for email in record.emails} - shared),
                amount=sum(record.amount for record in group),
                sources=sorted({record.source for record in group}),
            )
        )
    return clients


def build_report(read_page: Callable[[Source, int], bytes]) -> Report:
    """Загружает и объединяет обе выгрузки заново, не меняя сохранённые данные."""
    crm = _fetch_all("crm", SourcePage[CrmLead], read_page)
    erp = _fetch_all("erp", SourcePage[ErpClient], read_page)
    records = [
        _Record(
            "crm",
            lead.name,
            _phones([lead.phone]),
            _emails([lead.email]),
            lead.amount,
            lead.updated_at,
        )
        for lead in crm
        if lead.status != "spam"
    ]
    records.extend(
        _Record(
            "erp",
            client.full_name,
            _phones(client.contacts.phones),
            _emails(client.contacts.emails),
            client.balance,
            client.changed,
        )
        for client in erp
    )
    records = [record for record in records if record.phones or record.emails]
    merged_clients = _merge(records)
    clients = [client for client in merged_clients if client.amount >= MIN_CLIENT_AMOUNT]
    return Report(
        clients=clients,
        stats=Stats(
            crm_fetched=len(crm),
            erp_fetched=len(erp),
            records_dropped=len(crm) + len(erp) - len(records),
            duplicates_merged=len(records) - len(merged_clients),
            unique_clients=len(clients),
        ),
    )
