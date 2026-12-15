"""Local polling runner and Celery delivery. SQL is the durable dispatch source."""
import asyncio

from . import settings as cfg
from .event_loop import new_loop
from .tasks import DELIVERY_WINDOW_SECONDS, due, execute

async def local():
    while True:
        for key in await due():
            await execute(key)
        await asyncio.sleep(.25)

if __name__ == "__main__":
    asyncio.run(local(), loop_factory=new_loop)
else:
    from celery import Celery

    celery = Celery("breastcare", broker=cfg.BROKER_URL)
    celery.conf.update(task_ignore_result=True, task_acks_late=True,
                       worker_prefetch_multiplier=1, task_reject_on_worker_lost=True,
                       accept_content=["json"], task_serializer="json",
                       task_soft_time_limit=cfg.TASK_TIMEOUT+8, task_time_limit=cfg.TASK_TIMEOUT+12,
                       beat_schedule={"dispatch-pending": {"task":"breastcare.dispatch","schedule":2.0}})

    @celery.task(name="breastcare.execute")
    def deliver(task_id):
        asyncio.run(execute(task_id), loop_factory=new_loop)

    @celery.task(name="breastcare.dispatch", expires=2)
    def dispatch():
        for task_id in asyncio.run(due(reserve_delivery=True), loop_factory=new_loop):
            deliver.apply_async(args=(task_id,), expires=DELIVERY_WINDOW_SECONDS, retry=False)
