# Verse — Agent Instructions

- **Production:** Uses `docker-compose.prod.yml` (not `docker-compose.yml`). Set `DOCKER_API_VERSION=1.41` when deploying against Docker Engine 20.10.
- **React Context:** Always wrap functions exposed through a React context in `useCallback` to prevent infinite re-render loops when consumed in `useEffect` dependency arrays.
