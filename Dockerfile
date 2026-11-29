FROM node:22-alpine
WORKDIR /app
COPY r16b-server.zip /tmp/r16b-server.zip
RUN apk add --no-cache unzip \
    && echo "a9c984583c98db7c0076e65496417d31fbbf4281fc4e7464033ee08537a29071  /tmp/r16b-server.zip" | sha256sum -c - \
    && unzip -q /tmp/r16b-server.zip -d /app \
    && rm /tmp/r16b-server.zip \
    && npm test
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
