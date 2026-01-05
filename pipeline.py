import asyncio
import pandas as pd

from crawlers.BaseMatchesCrawler import BaseMatchesCrawler
from crawlers.BaseMatchScrapper import BaseMatchScrapper


async def main():

    matches = BaseMatchesCrawler().get_matches_link()
    task_queue = asyncio.Queue()
    result_queue = asyncio.Queue()
    NUM_WORKERS = 10
    print(f'FOUND {len(matches)} matches')
    for match in matches:
        await task_queue.put(match)
    for _ in range(NUM_WORKERS):
        await task_queue.put(None)
    
    workers = []

    for _ in range(NUM_WORKERS):
        base_match_scrapper = BaseMatchScrapper(task_queue, result_queue)
        workers.append(asyncio.create_task(base_match_scrapper.run()))

    match_data = []
    processed_matches = 0
    while processed_matches <= len(matches):
        result = await result_queue.get()
        if result is None:
            break
        match_data.append(result)
        processed_matches += 1
    
    await asyncio.gather(*workers)

    # results do df
    main_df = pd.concat(match_data, ignore_index=True)
    main_df.to_csv('test.csv', index=False)
    return match_data

if __name__ == "__main__":
    asyncio.run(main())
    
    