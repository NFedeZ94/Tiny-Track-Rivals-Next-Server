FROM node:22-alpine
WORKDIR /app
COPY r16b6-server.zip /tmp/r16b6-server.zip
RUN apk add --no-cache unzip \
    && echo "69fc71b6c76d7d902b2f906d6aeb8e1f3b093c50f301285a26cecabf7efd921a  /tmp/r16b6-server.zip" | sha256sum -c - \
    && unzip -tq /tmp/r16b6-server.zip \
    && unzip -q /tmp/r16b6-server.zip -d /app \
    && rm /tmp/r16b6-server.zip \
    && npm test
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
