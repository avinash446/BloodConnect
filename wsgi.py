"""Entry point for hosting (PythonAnywhere / Render / gunicorn):  gunicorn wsgi:app"""
from app import app as application  # PythonAnywhere looks for `application`
app = application
