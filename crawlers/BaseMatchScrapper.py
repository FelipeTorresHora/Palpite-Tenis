import pandas as pd
import asyncio
import httpx
import re
import io

from bs4 import BeautifulSoup
from datetime import datetime

from crawlers.BaseCrawler import BaseCrawler

class BaseMatchScrapper(BaseCrawler):        
    def _extract_title_and_score(self, html_text: str) -> tuple[str | None, str | None]:
        soup = BeautifulSoup(html_text, 'html.parser')
        title_el = soup.find('h2') or soup.find('h1') or soup.title
        title = title_el.get_text(" ", strip=True) if title_el else None

        # procura por uma linha do tipo "X d. Y 6-3 6-2"
        raw_text = html_text.replace("\\n", " ").replace("\\'", "'")
        text = soup.get_text(" ", strip=True)
        score_line = None
        name_pattern = r"[A-Za-zÀ-ÖØ-öø-ÿ0-9'\\-\\.\\s\\(\\)]+?"
        score_pattern = r"\\d[^<\\n']+"
        patterns = [
            rf"(?P<winner>{name_pattern})\\s+(?P<sep>d\\.?|def\\.?|defeated|beat|bt\\.?|bt)\\s+(?P<loser>{name_pattern})\\s+(?P<score>{score_pattern})",
        ]
        for source in [text, raw_text, title or ""]:
            for pattern in patterns:
                match = re.search(pattern, source, flags=re.IGNORECASE)
                if match:
                    winner = match.group("winner").strip()
                    loser = match.group("loser").strip()
                    score = match.group("score").strip()
                    score_line = f"{winner} d. {loser} {score}"
                    break
            if score_line:
                break

        return title, score_line

    def _extract_overview_table(self, html_text: str) -> pd.DataFrame | None:
        pattern = r"var overview = '(.*?)';" #table overall stats, existem outras tabelas com outros stats 
        match = re.search(pattern, html_text, re.DOTALL)
        
        if not match:
            return None

        table_html_string = match.group(1)
        table_html_string = table_html_string.replace("\\n", "").replace("\\'", "'")
        soup = BeautifulSoup(table_html_string, 'html.parser')
        table = soup.find('table', {'id': 'reportable'}) or soup.find('table')
        if table is None:
            return None
        df = pd.read_html(io.StringIO(str(table)))[0]

        # filtragem básica do dataframe, depois fazer um consumer para isso
        if 'A%' in df.columns:
            df = df.dropna(subset=['A%'])
        df = df.reset_index(drop=True)
        
        return df

    async def _get_match_info(self, client : httpx.AsyncClient, match_url : str):
        req = await client.get(match_url)
        title, score_line = self._extract_title_and_score(req.text)
        df = self._extract_overview_table(req.text)
        if df is None:
            return {
                "url": match_url,
                "title": title,
                "score_line": score_line,
                "error": "overview_table_not_found",
            }
        return {
            "url": match_url,
            "title": title,
            "score_line": score_line,
            "overview_df": df,
        }

    async def process_task(self, page_to_process):
        async with httpx.AsyncClient() as client:
            processed_data = await self._get_match_info(client, page_to_process)
        
        return processed_data
