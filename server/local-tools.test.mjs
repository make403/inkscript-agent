import test from "node:test";
import assert from "node:assert/strict";
import { tryWeatherAnswer } from "./local-tools.mjs";

function jsonResponse(payload, ok = true) {
  return {
    ok,
    status: ok ? 200 : 500,
    async json() {
      return payload;
    }
  };
}

test("weather tool resolves city and formats current weather", async () => {
  const calls = [];
  const fetchImpl = async (url) => {
    calls.push(String(url));
    if (String(url).includes("geocoding-api")) {
      return jsonResponse({
        results: [{
          name: "郑州",
          latitude: 34.75778,
          longitude: 113.64861,
          timezone: "Asia/Shanghai",
          country: "中国",
          admin1: "河南"
        }]
      });
    }
    return jsonResponse({
      current: {
        time: "2026-09-23T17:30",
        temperature_2m: 27.7,
        apparent_temperature: 30.1,
        weather_code: 3,
        wind_speed_10m: 4.5
      }
    });
  };

  const result = await tryWeatherAnswer("现在郑州的气温", fetchImpl);
  assert.match(result.content, /郑州当前气温 27\.7°C/);
  assert.match(result.content, /体感 30\.1°C/);
  assert.match(result.content, /阴/);
  assert.equal(result.metadata.source, "weather_tool");
  assert.equal(calls.length, 2);
});

test("weather tool ignores script creation requests", async () => {
  const result = await tryWeatherAnswer("写一个天气题材短剧", async () => {
    throw new Error("should not be called");
  });
  assert.equal(result, null);
});
