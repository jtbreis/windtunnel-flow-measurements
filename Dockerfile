FROM python:3.12-slim
WORKDIR /app
COPY webui/requirements.txt webui/requirements.txt
RUN pip install --no-cache-dir -r webui/requirements.txt
# Lab package for sensor conversion and the HDF5 layout (git submodule)
COPY packages/data_acquisition packages/data_acquisition
RUN pip install --no-cache-dir ./packages/data_acquisition
COPY sensors sensors
COPY webui webui
ENV PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["uvicorn", "webui.app.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
