FROM apify/actor-python:3.13

COPY requirements.txt ./
RUN echo "Python version:" && python --version \
 && pip install --no-cache-dir -r requirements.txt \
 && pip freeze

COPY . ./
RUN python -m compileall -q src/

CMD ["python", "-m", "src"]
