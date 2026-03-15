"""Aurora PostgreSQL client – read-only access to tiger_etf schema."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import date
from typing import Any, Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

SCHEMA = "tiger_etf"


class RdbClient:
    def __init__(self) -> None:
        self._writer_engine: Engine | None = None
        self._reader_engine: Engine | None = None
        self._ReaderSession: sessionmaker | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def init(self) -> None:
        try:
            engine_kwargs = dict(
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
            )
            self._writer_engine = create_engine(settings.database_url, **engine_kwargs)
            reader_url = settings.database_url_read
            self._reader_engine = create_engine(reader_url, **engine_kwargs)
            self._ReaderSession = sessionmaker(
                bind=self._reader_engine, expire_on_commit=False
            )
            logger.info("RdbClient initialised (reader=%s)", reader_url[:40])
        except Exception:
            logger.exception("RdbClient init failed – RDB disabled")
            self._ReaderSession = None

    def close(self) -> None:
        if self._writer_engine:
            self._writer_engine.dispose()
        if self._reader_engine:
            self._reader_engine.dispose()
        logger.info("RdbClient closed")

    @property
    def available(self) -> bool:
        return self._ReaderSession is not None

    @contextmanager
    def _session(self) -> Generator[Session, None, None]:
        if self._ReaderSession is None:
            raise RuntimeError("RdbClient not initialised or disabled")
        session = self._ReaderSession()
        try:
            yield session
        finally:
            session.close()

    # ------------------------------------------------------------------
    # Product queries
    # ------------------------------------------------------------------

    def get_product_by_code(self, ksd_fund_code: str) -> dict[str, Any] | None:
        with self._session() as s:
            row = s.execute(
                text(f"SELECT * FROM {SCHEMA}.etf_products WHERE ksd_fund_code = :code"),
                {"code": ksd_fund_code},
            ).mappings().first()
            return dict(row) if row else None

    def get_product_by_name(self, name_ko: str) -> dict[str, Any] | None:
        with self._session() as s:
            row = s.execute(
                text(
                    f"SELECT * FROM {SCHEMA}.etf_products "
                    "WHERE name_ko ILIKE :pattern AND is_active = true "
                    "ORDER BY aum DESC NULLS LAST LIMIT 1"
                ),
                {"pattern": f"%{name_ko}%"},
            ).mappings().first()
            return dict(row) if row else None

    def search_products(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = s.execute(
                text(
                    f"SELECT * FROM {SCHEMA}.etf_products "
                    "WHERE (name_ko ILIKE :pattern OR ticker ILIKE :pattern) "
                    "AND is_active = true "
                    "ORDER BY aum DESC NULLS LAST LIMIT :lim"
                ),
                {"pattern": f"%{query}%", "lim": limit},
            ).mappings().all()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Holdings
    # ------------------------------------------------------------------

    def get_holdings(
        self, ksd_fund_code: str, as_of_date: date | None = None
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            if as_of_date:
                rows = s.execute(
                    text(
                        f"SELECT * FROM {SCHEMA}.etf_holdings "
                        "WHERE ksd_fund_code = :code AND as_of_date = :dt "
                        "ORDER BY weight_pct DESC NULLS LAST"
                    ),
                    {"code": ksd_fund_code, "dt": as_of_date},
                ).mappings().all()
            else:
                rows = s.execute(
                    text(
                        f"SELECT * FROM {SCHEMA}.etf_holdings "
                        "WHERE ksd_fund_code = :code "
                        "AND as_of_date = ("
                        f"  SELECT MAX(as_of_date) FROM {SCHEMA}.etf_holdings "
                        "  WHERE ksd_fund_code = :code"
                        ") ORDER BY weight_pct DESC NULLS LAST"
                    ),
                    {"code": ksd_fund_code},
                ).mappings().all()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Performance
    # ------------------------------------------------------------------

    def get_performance(self, ksd_fund_code: str) -> dict[str, Any] | None:
        with self._session() as s:
            row = s.execute(
                text(
                    f"SELECT * FROM {SCHEMA}.etf_performance "
                    "WHERE ksd_fund_code = :code "
                    "ORDER BY as_of_date DESC NULLS LAST LIMIT 1"
                ),
                {"code": ksd_fund_code},
            ).mappings().first()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Daily price
    # ------------------------------------------------------------------

    def get_daily_price(
        self, ksd_fund_code: str, limit: int = 30
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = s.execute(
                text(
                    f"SELECT * FROM {SCHEMA}.etf_daily_prices "
                    "WHERE ksd_fund_code = :code "
                    "ORDER BY trade_date DESC LIMIT :lim"
                ),
                {"code": ksd_fund_code, "lim": limit},
            ).mappings().all()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Distributions
    # ------------------------------------------------------------------

    def get_distributions(self, ksd_fund_code: str) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = s.execute(
                text(
                    f"SELECT * FROM {SCHEMA}.etf_distributions "
                    "WHERE ksd_fund_code = :code "
                    "ORDER BY ex_date DESC"
                ),
                {"code": ksd_fund_code},
            ).mappings().all()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    def ping(self) -> bool:
        try:
            with self._session() as s:
                s.execute(text("SELECT 1"))
            return True
        except Exception:
            logger.exception("RDB ping failed")
            return False
