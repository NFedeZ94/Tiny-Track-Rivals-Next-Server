FROM node:22-alpine
WORKDIR /app
COPY r16b3-server.zip /tmp/r16b3-server.zip
RUN apk add --no-cache unzip \
    && echo "2a52774c91a0cfd96e87a96bac6c3603020e28f58a07d1e225d8a876f47acb74  /tmp/r16b3-server.zip" | sha256sum -c - \
    && unzip -q /tmp/r16b3-server.zip -d /app \
    && rm /tmp/r16b3-server.zip \
    && npm test
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
