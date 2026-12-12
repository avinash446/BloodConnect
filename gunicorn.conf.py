# Read automatically by "gunicorn wsgi:app". Threads let many people use the site at the same time.
workers = 1
threads = 8
timeout = 60
