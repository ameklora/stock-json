from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.service import StockService


async def init_scheduler(stock_service: StockService):
    # Получаем уже созданный сервис с общей HTTP-сессией.
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")

    scheduler.add_job(
        stock_service.get_ms_stocks,
        'cron',
        coalesce=True,
        id='update_stock',
        minute=0,
        second=0,
        max_instances=1
    )
    scheduler.start()
    print("Планировщик запущен:", scheduler.running)
    scheduler.print_jobs()
    
    return scheduler

