FROM node:22-alpine
WORKDIR /app
COPY r16b3-server.zip /tmp/r16b3-server.zip
COPY r16b4-reverse-patch.py /tmp/r16b4-reverse-patch.py
RUN apk add --no-cache unzip python3 \
    && echo "2a52774c91a0cfd96e87a96bac6c3603020e28f58a07d1e225d8a876f47acb74  /tmp/r16b3-server.zip" | sha256sum -c - \
    && unzip -tq /tmp/r16b3-server.zip \
    && unzip -q /tmp/r16b3-server.zip -d /app \
    && python3 /tmp/r16b4-reverse-patch.py /app --server \
    && rm /tmp/r16b3-server.zip /tmp/r16b4-reverse-patch.py \
    && npm test \
    && apk del python3 unzip
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
