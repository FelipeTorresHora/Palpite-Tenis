import pandas as pd
import asyncio
import httpx
import re
import io

from bs4 import BeautifulSoup
from datetime import datetime

from crawlers.BaseCrawler import BaseCrawler

class BaseMatchScrapper(BaseCrawler):        
    async def _get_match_info(self, client : httpx.AsyncClient, match_url : str):
        req = await client.get(match_url)
        pattern = r"var overview = '(.*?)';" #table overall stats, existem outras tabelas com outros stats 
        match = re.search(pattern, req.text, re.DOTALL)
        
        if match:
            table_html_string = match.group(1)
            table_html_string = table_html_string.replace("\\n", "").replace("\\'", "'")
            soup = BeautifulSoup(table_html_string, 'html.parser')
            table = soup.find('table', {'id': 'reportable'})
            df = pd.read_html(io.StringIO(str(table)))[0]

            #filtragem básica do dataframe, depois fazer um consumer para isso
            df = df.dropna(subset=['A%'])
            df = df.reset_index(drop=True)
            
            return df

    async def process_task(self, page_to_process):
        async with httpx.AsyncClient() as client:
            processed_data = await self._get_match_info(client, page_to_process)
        
        return processed_data