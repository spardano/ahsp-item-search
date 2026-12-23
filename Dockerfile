FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    AHSP_DATA_DIR=.

# Set working directory awal
WORKDIR /code

# Install dependencies terlebih dahulu agar layer ter-cache
COPY requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

# Buat non-root user dengan UID 1000 (standar Hugging Face Spaces)
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

WORKDIR $HOME/app

# Salin seluruh isi proyek dengan hak milik user
COPY --chown=user . $HOME/app

# Hugging Face Spaces mengekspos port 7860 secara default
EXPOSE 7860

# Jalankan FastAPI dengan Uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]

