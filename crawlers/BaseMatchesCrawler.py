import httpx
import re

import pandas as pd
from bs4 import BeautifulSoup
from datetime import datetime

from crawlers.clean_dataset_builder import CHARTING_MATCHES_URL, load_charting_matches


class BaseMatchesCrawler(): # não tem motivo para esse crawler ser async, visto que ele só irá rodar uma única vez por pipeline.
    def __init__(
        self,
        start_date: datetime | None = None,
        gender: str | None = "M",
        charting_matches_source: str | None = None,
        use_charting_list: bool = True,
    ):
        self.BASE_URL = 'https://www.tennisabstract.com/charting/'
        self.START_DATE = start_date or datetime.strptime('2025-01-01', '%Y-%m-%d')
        self.gender = gender.upper() if gender else None
        self.charting_matches_source = charting_matches_source or CHARTING_MATCHES_URL
        self.use_charting_list = use_charting_list

    def _verify_match_date(self, match_link: str | None, limit_date: datetime) -> bool:
        if not match_link:
            return False
        padrao = r'^(\d{8})'
        match = re.search(padrao, match_link)
        try:
            if match:
                data_str = match.group(1)
                match_date = datetime.strptime(data_str, "%Y%m%d")
                return match_date >= limit_date
        except ValueError: # talvez não seja a melhor maneira de fazer isso, mas tem algumas datas como "20170890" que estão mal formatadas
            year = int(data_str[0:4])
            return year >= self.START_DATE.year
        return False

    def _extract_match_slug(self, match_link: str | None) -> str | None:
        if not match_link:
            return None
        # aceita href absoluto ou relativo
        slug = match_link.split("?")[0].split("/")[-1]
        return slug or None

    def _is_match_link(self, match_link: str | None) -> bool:
        slug = self._extract_match_slug(match_link)
        if not slug or not slug.endswith(".html"):
            return False
        if not re.match(r"^\d{8}-[MW]-", slug):
            return False
        if self.gender and f"-{self.gender}-" not in slug:
            return False
        return True

    def _links_from_base_page(self) -> list[str]:
        req = httpx.get(self.BASE_URL)
        soup = BeautifulSoup(req.content, 'html.parser')

        all_links = soup.find_all('a')
        matches_link: list[str] = []
        for link in all_links:
            actual_link = link.get('href')
            if not self._is_match_link(actual_link):
                continue
            slug = self._extract_match_slug(actual_link)
            if not self._verify_match_date(slug, self.START_DATE):
                continue
            full_link = actual_link if actual_link.startswith("http") else f'{self.BASE_URL}{actual_link}'
            matches_link.append(full_link)

        return matches_link

    def _links_from_charting_matches(self) -> list[str]:
        try:
            charting_matches = load_charting_matches(self.charting_matches_source)
        except Exception:
            return []

        if charting_matches.empty or "match_id" not in charting_matches.columns:
            return []

        matches = charting_matches.copy()
        start_int = int(self.START_DATE.strftime("%Y%m%d"))
        if "date" in matches.columns:
            date_numeric = pd.to_numeric(matches["date"], errors="coerce")
            mask = date_numeric >= start_int
            if date_numeric.isna().any():
                mask = mask | matches["match_id"].astype(str).apply(
                    lambda value: self._verify_match_date(value, self.START_DATE)
                )
            matches = matches[mask]
        else:
            matches = matches[matches["match_id"].astype(str).apply(
                lambda value: self._verify_match_date(value, self.START_DATE)
            )]

        if self.gender:
            matches = matches[matches["match_id"].astype(str).str.contains(f"-{self.gender}-", na=False)]

        links: list[str] = []
        for match_id in matches["match_id"].astype(str):
            if not match_id or match_id.lower() == "nan":
                continue
            if match_id.startswith("http"):
                link = match_id
            else:
                slug = match_id if match_id.endswith(".html") else f"{match_id}.html"
                link = f"{self.BASE_URL}{slug}"
            if self._is_match_link(link):
                links.append(link)

        return links

    def get_matches_link(self) -> list:
        matches_link: list[str] = []
        matches_link.extend(self._links_from_base_page())

        if self.use_charting_list:
            matches_link.extend(self._links_from_charting_matches())

        seen = set()
        unique_links = []
        for link in matches_link:
            if link in seen:
                continue
            seen.add(link)
            unique_links.append(link)

        return unique_links
