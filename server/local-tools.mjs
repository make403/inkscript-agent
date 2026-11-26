const weatherCodes = {
  0: "晴",
  1: "大致晴朗",
  2: "局部多云",
  3: "阴",
  45: "有雾",
  48: "雾凇",
  51: "小毛毛雨",
  53: "毛毛雨",
  55: "强毛毛雨",
  56: "轻微冻雨",
  57: "较强冻雨",
  61: "小雨",
  63: "中雨",
  65: "大雨",
  66: "轻微冻雨",
  67: "强冻雨",
  71: "小雪",
  73: "中雪",
  75: "大雪",
  77: "雪粒",
  80: "小阵雨",
  81: "阵雨",
  82: "强阵雨",
  85: "小阵雪",
  86: "强阵雪",
  95: "雷暴",
  96: "雷暴伴小冰雹",
  99: "雷暴伴强冰雹"
};

const creativeTerms = ["短剧", "剧本", "故事", "大纲", "分集", "人物", "角色", "剧情", "编剧", "台词", "对白"];

function extractCity(content) {
  if (!/(天气|气温|温度|多少度|冷|热)/.test(content)) return "";
  if (creativeTerms.some((term) => content.includes(term))) return "";
  return String(content)
    .replace(/请问|帮我|查一下|查询|现在|当前|今天|实时|的|天气|气温|温度|多少度|怎么样|如何|呢|？|\?/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .split(" ")
    .find((part) => /^[\u4e00-\u9fa5]{2,12}$/.test(part)) || "";
}

function weatherText(code) {
  return weatherCodes[Number(code)] || "天气状况未知";
}

export async function tryWeatherAnswer(content, fetchImpl = fetch) {
  const city = extractCity(content);
  if (!city) return null;

  const geocodeUrl = new URL("https://geocoding-api.open-meteo.com/v1/search");
  geocodeUrl.searchParams.set("name", city);
  geocodeUrl.searchParams.set("count", "1");
  geocodeUrl.searchParams.set("language", "zh");
  geocodeUrl.searchParams.set("format", "json");
  const geocodeResponse = await fetchImpl(geocodeUrl, { signal: AbortSignal.timeout(12000) });
  if (!geocodeResponse.ok) throw new Error(`城市查询失败：${geocodeResponse.status}`);
  const geocode = await geocodeResponse.json();
  const location = geocode.results?.[0];
  if (!location) return null;

  const forecastUrl = new URL("https://api.open-meteo.com/v1/forecast");
  forecastUrl.searchParams.set("latitude", String(location.latitude));
  forecastUrl.searchParams.set("longitude", String(location.longitude));
  forecastUrl.searchParams.set("current", "temperature_2m,apparent_temperature,weather_code,wind_speed_10m");
  forecastUrl.searchParams.set("timezone", location.timezone || "auto");
  const forecastResponse = await fetchImpl(forecastUrl, { signal: AbortSignal.timeout(12000) });
  if (!forecastResponse.ok) throw new Error(`天气查询失败：${forecastResponse.status}`);
  const forecast = await forecastResponse.json();
  const current = forecast.current;
  if (!current) return null;

  return {
    content: [
      `${location.name}当前气温 ${current.temperature_2m}°C，体感 ${current.apparent_temperature}°C，`,
      `${weatherText(current.weather_code)}，风速 ${current.wind_speed_10m} km/h。`,
      `数据更新时间：${current.time}。`
    ].join(""),
    metadata: {
      source: "weather_tool",
      provider: "Open-Meteo",
      city: location.name,
      country: location.country,
      admin1: location.admin1,
      weatherCode: current.weather_code
    }
  };
}

export async function tryLocalToolAnswer(content) {
  return tryWeatherAnswer(content);
}
