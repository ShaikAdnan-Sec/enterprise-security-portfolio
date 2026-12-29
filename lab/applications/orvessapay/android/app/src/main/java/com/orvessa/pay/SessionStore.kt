package com.orvessa.pay

import android.content.Context
import androidx.core.content.edit
import java.util.UUID

data class Session(val accessToken: String, val refreshToken: String, val expiresAt: Long)

class SessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("session", Context.MODE_PRIVATE)

    var session: Session?
        get() {
            val access = prefs.getString("access_token", null) ?: return null
            val refresh = prefs.getString("refresh_token", null) ?: return null
            return Session(access, refresh, prefs.getLong("expires_at", 0))
        }
        set(value) {
            prefs.edit {
                if (value == null) {
                    remove("access_token")
                    remove("refresh_token")
                    remove("expires_at")
                } else {
                    putString("access_token", value.accessToken)
                    putString("refresh_token", value.refreshToken)
                    putLong("expires_at", value.expiresAt)
                }
            }
        }

    val deviceId: String
        get() = prefs.getString("device_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit { putString("device_id", it) }
        }
}
