"""Read meeting dates and descriptions from official Utah Public Notice pages."""

import re
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup


def notice_links(html, base_url, title_pattern):
    soup = BeautifulSoup(html, 'html.parser')
    urls = []
    for row in soup.find_all('tr'):
        for anchor in row.find_all('a', href=True):
            path = anchor['href']
            title = anchor.get_text(' ', strip=True)
            if (re.fullmatch(r'/pmn/sitemap/notice/\d+\.html', path)
                    and 'cancel' not in title.lower() and re.search(title_pattern, title, re.I)):
                url = urljoin(base_url, path)
                if url not in urls:
                    urls.append(url)
    return urls


def notice_details(html):
    soup = BeautifulSoup(html, 'html.parser')
    agenda = soup.select_one('dd.agenda')
    event = soup.find('dt', string='Event Start Date & Time')
    date_cell = event and event.find_next_sibling('dd')
    if not agenda or not date_cell:
        return None, ''
    date_text = re.match(r'[A-Za-z]+ \d{1,2}, \d{4}', date_cell.get_text(' ', strip=True))
    if not date_text:
        return None, ''
    try:
        meeting_date = datetime.strptime(date_text[0], '%B %d, %Y').date().isoformat()
    except ValueError:
        return None, ''
    return meeting_date, agenda.get_text().strip()
