package com.aalzomaniac.geovpn

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

data class WgProfile(
    val id: String,
    val name: String,
    val country: String,
    val configText: String,
) {
    val isFullTunnel: Boolean
        get() = configText.replace(" ", "").contains("0.0.0.0/0")
}

class ProfileRepository(context: Context) {
    private val prefs = context.getSharedPreferences("geovpn_profiles", Context.MODE_PRIVATE)

    fun loadProfiles(): List<WgProfile> {
        val raw = prefs.getString("items", "[]") ?: "[]"
        val arr = JSONArray(raw)
        val out = mutableListOf<WgProfile>()
        for (i in 0 until arr.length()) {
            val obj = arr.getJSONObject(i)
            out.add(
                WgProfile(
                    id = obj.getString("id"),
                    name = obj.getString("name"),
                    country = obj.optString("country", "Custom"),
                    configText = obj.getString("configText"),
                )
            )
        }
        return out
    }

    fun saveProfiles(profiles: List<WgProfile>) {
        val arr = JSONArray()
        profiles.forEach { p ->
            arr.put(
                JSONObject()
                    .put("id", p.id)
                    .put("name", p.name)
                    .put("country", p.country)
                    .put("configText", p.configText)
            )
        }
        prefs.edit().putString("items", arr.toString()).apply()
    }

    fun getActiveId(): String? = prefs.getString("active_id", null)

    fun setActiveId(id: String?) {
        prefs.edit().putString("active_id", id).apply()
    }
}
