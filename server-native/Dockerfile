FROM mcr.microsoft.com/playwright/python:v1.56.0-noble
RUN pip install --no-cache-dir playwright==1.56.0 Pillow==13.0.0 pillow-heif==1.9.0 pypdf==6.1.3
WORKDIR /app
COPY worker.py /app/worker.py
RUN python -m py_compile /app/worker.py
USER pwuser
EXPOSE 8765
ENTRYPOINT ["python","-u","/app/worker.py"]
