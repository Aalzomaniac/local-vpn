package com.aalzomaniac.geovpn

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class GeoResult(
    val ok: Boolean,
    val ip: String = "Unknown",
    val country: String = "Unknown",
    val countryCode: String = "",
    val city: String = "",
    val isp: String = "",
    val error: String = "",
)

object GeoChecker {
    private fun fetchJson(urlString: String): JSONObject {
        val conn = URL(urlString).openConnection() as HttpURLConnection
        conn.connectTimeout = 7000
        conn.readTimeout = 7000
        conn.setRequestProperty("User-Agent", "GeoVPN-Android/1.0")
        return try {
            val text = conn.inputStream.bufferedReader().use { it.readText() }
            JSONObject(text)
        } finally {
            conn.disconnect()
        }
    }

    suspend fun check(): GeoResult = withContext(Dispatchers.IO) {
        try {
            val j = fetchJson("https://ipapi.co/json/")
            val ip = j.optString("ip", "")
            if (ip.isNotBlank()) {
                return@withContext GeoResult(
                    ok = true,
                    ip = ip,
                    country = j.optString("country_name", "Unknown"),
                    countryCode = j.optString("country_code", ""),
                    city = j.optString("city", ""),
                    isp = j.optString("org", ""),
                )
            }
        } catch (_: Exception) {
        }

        try {
            val j = fetchJson("https://ipinfo.io/json")
            val ip = j.optString("ip", "")
            if (ip.isNotBlank()) {
                return@withContext GeoResult(
                    ok = true,
                    ip = ip,
                    country = j.optString("country", "Unknown"),
                    countryCode = j.optString("country", ""),
                    city = j.optString("city", ""),
                    isp = j.optString("org", ""),
                )
            }
        } catch (e: Exception) {
            return@withContext GeoResult(ok = false, error = "Check failed: ${e.message}")
        }

        GeoResult(ok = false, error = "Unable to reach IP lookup service.")
    }
}
