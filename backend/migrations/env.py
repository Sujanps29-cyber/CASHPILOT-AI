import time
from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from app.main import Base, database_url

url = database_url()

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    connect_args = {'connect_timeout': 15} if str(url).startswith('postgresql') else {}
    engine = create_engine(url, connect_args=connect_args)
    for attempt in range(1, 6):
        try:
            with engine.connect() as conn:
                context.configure(connection=conn, target_metadata=Base.metadata)
                with context.begin_transaction():
                    context.run_migrations()
            break
        except OperationalError:
            if attempt == 5:
                raise
            print(f'[alembic] Database not ready (attempt {attempt}/5), retrying in 3s...', flush=True)
            time.sleep(3)
