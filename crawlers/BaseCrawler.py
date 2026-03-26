import asyncio


class BaseCrawler():
    def __init__(self, queue, result_queue):
        self.queue : asyncio.Queue = queue
        self.result_queue : asyncio.Queue = result_queue
    

    async def process_task(self, page_to_process):
        raise NotImplementedError("")
    
    async def run(self):
        while True:
            page_to_process = await self.queue.get()

            if page_to_process is None: # sinal de parada
                await self.result_queue.put(None)
                self.queue.task_done()
                break

            processed_data = await asyncio.wait_for(
                self.process_task(page_to_process),
                timeout=60
            )

            await self.result_queue.put(processed_data)