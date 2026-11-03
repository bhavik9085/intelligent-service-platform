const API_KEY = process.env.NEXT_PUBLIC_GEOAPIFY_API_KEY || "";

export async function reverseGeocodeAddress(
  latitude: number,
  longitude: number
): Promise<string> {
  const fallback = `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
  if (!API_KEY) return fallback;

  const url =
    `https://api.geoapify.com/v1/geocode/reverse?lat=${latitude}` +
    `&lon=${longitude}&apiKey=${API_KEY}`;

  const res = await fetch(url);
  if (!res.ok) return fallback;

  const data = await res.json();
  const formatted = data?.features?.[0]?.properties?.formatted;
  return typeof formatted === "string" && formatted.trim()
    ? formatted
    : fallback;
}
