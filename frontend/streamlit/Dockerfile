FROM python:3.11-slim

WORKDIR /srv/streamlit
RUN pip install --no-cache-dir streamlit
COPY frontend/streamlit ./frontend/streamlit

EXPOSE 8501
CMD ["streamlit", "run", "frontend/streamlit/app.py", "--server.address", "0.0.0.0"]
