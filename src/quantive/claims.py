"""Turn accepted quotes into evidence objects. Verification stays with the quote check."""

from quantive.models import Claim, EvidenceQuote


def claims_from_quotes(quotes: list[EvidenceQuote]) -> list[Claim]:
    claims: list[Claim] = []
    for index, quote in enumerate(quotes, start=1):
        claims.append(
            Claim(
                claim_id=f"claim_{index:03d}",
                statement=quote.quote,
                source_id=quote.source,
                source_type="financial_report",
                period=quote.period_end,
                page=None,
                quote=quote.quote,
                verified=True,
            )
        )
    return claims
