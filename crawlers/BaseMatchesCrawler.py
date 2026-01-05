import httpx
import re

from bs4 import BeautifulSoup
from datetime import datetime


class BaseMatchesCrawler(): # não tem motivo para esse crawler ser async, visto que ele só irá rodar uma única vez por pipeline.
    def __init__(self):
        self.BASE_URL = 'https://www.tennisabstract.com/charting/'
        self.START_DATE = datetime.strptime('2025-01-01', '%Y-%m-%d')

    def _verify_match_date(self, match_link: str, limit_date: datetime) -> bool:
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
    
    def get_matches_link(self) -> list:
        req = httpx.get('https://www.tennisabstract.com/charting/')
        soup = BeautifulSoup(req.content, 'html.parser')
        
        all_links = soup.find_all('a')
        matches_link = []
        for link in all_links:
            actual_link = link.get('href')
            if self._verify_match_date(actual_link, self.START_DATE):
                matches_link.append(f'{self.BASE_URL}{actual_link}')

        return matches_link