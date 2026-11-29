FROM node:22-alpine
WORKDIR /app
COPY r16b1-server.zip /tmp/r16b1-server.zip
RUN apk add --no-cache unzip \
    && echo "b08b6502a3a0d28a70bcb0422c7327065afd4d5e46b1c699a611fdfc03b3634b  /tmp/r16b1-server.zip" | sha256sum -c - \
    && unzip -q /tmp/r16b1-server.zip -d /app \
    && rm /tmp/r16b1-server.zip \
    && npm test
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
