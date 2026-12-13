FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --system vrtravel \
    && useradd --system --gid vrtravel --no-create-home vrtravel
COPY --chown=vrtravel:vrtravel . .
RUN chmod +x entrypoint.sh && mkdir -p media/uploads staticfiles \
    && chown -R vrtravel:vrtravel media staticfiles
USER vrtravel
EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
