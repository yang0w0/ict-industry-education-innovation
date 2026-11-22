from common import job_lock, measure, write_baseline

with job_lock():
    write_baseline()
    measure("b2048", 2048, 64)
