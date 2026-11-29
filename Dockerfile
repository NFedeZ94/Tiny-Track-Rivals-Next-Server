FROM node:22-alpine
WORKDIR /app
COPY r16a-reconnect-server.zip /tmp/r16a-reconnect-server.zip
RUN apk add --no-cache unzip \
    && echo "bb4b5566919e22d028ef66e4ed8c2e9f49713a30c97fa97e0ec4664bf31f51ad  /tmp/r16a-reconnect-server.zip" | sha256sum -c - \
    && unzip -q /tmp/r16a-reconnect-server.zip -d /app \
    && rm /tmp/r16a-reconnect-server.zip \
    && npm test
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
