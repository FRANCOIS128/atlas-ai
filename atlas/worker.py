"""Celery transport. PostgreSQL owns the import state and source identifiers."""

from celery import Celery

from atlas.config import Settings


def application(settings):
    app = Celery("atlas", broker=settings.broker_url, set_as_current=False)
    app.conf.update(
        task_default_queue=settings.db_name,
        task_serializer="json",
        accept_content=["json"],
        task_ignore_result=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        broker_transport_options={
            "visibility_timeout": 60,
            "max_retries": 0,
            "socket_connect_timeout": 2,
            "socket_timeout": 3,
        },
        task_publish_retry=False,
        broker_connection_timeout=3,
    )
    return app


if __name__ == "__main__":
    settings = Settings()
    celery = application(settings)

    @celery.task(name="atlas.import_version")
    def process(job_id: int):
        from atlas.jobs import run_job

        run_job(settings, job_id)

    celery.worker_main(
        [
            "worker",
            "--pool=solo",
            "--concurrency=1",
            "--loglevel=WARNING",
            "--without-gossip",
            "--without-mingle",
            "--without-heartbeat",
            "--hostname",
            f"atlas-{settings.db_name}@%h",
        ]
    )
