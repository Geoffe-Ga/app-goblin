# Sample app

A made-up salon's booking page: a Python server and a TypeScript page. The tests copy it and give the copy what it needs for Railway.

The tests use no network, so they can't build the container. After a change to `plugin/templates/railway/`, try it by hand on a computer with Docker:

```bash
cp -r tests/deploy/sample_app /tmp/sample-salon
python3 plugin/scripts/deploy.py prepare /tmp/sample-salon --app-name "Sample salon" --repo example/sample-salon --server salon.server:app
docker build -t sample-salon /tmp/sample-salon
docker run --rm -e PORT=9000 -p 9000:9000 sample-salon
curl http://localhost:9000/health
```

Its packages are the newest ones that `safety.py package` lets through. To update them, change the versions in `package.json` and run `npm install --package-lock-only` in this folder.

It answers `{"status":"ok"}`, and `http://localhost:9000` shows the page. Its button shows two made-up openings.
