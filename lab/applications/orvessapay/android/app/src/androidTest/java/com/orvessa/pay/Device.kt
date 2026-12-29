package com.orvessa.pay

import androidx.test.platform.app.InstrumentationRegistry
import java.net.URL

object Device {
    private val args = InstrumentationRegistry.getArguments()

    fun arg(name: String): String = args.getString(name) ?: error("missing instrumentation argument $name")

    fun messages(phone: String): List<String> {
        val inbox = URL(arg("inbox") + "/v1/sims/sim-" + phone.removePrefix("+") + "/messages").readText()
        return Regex("\"body\":\"([^\"]*)\"").findAll(inbox).map { it.groupValues[1] }.toList()
    }

    fun code(phone: String, seen: Int): String {
        repeat(60) {
            val bodies = messages(phone)
            if (bodies.size > seen) return Regex("\\b([0-9]{6})\\b").find(bodies.last())!!.groupValues[1]
            Thread.sleep(500)
        }
        error("no code reached $phone")
    }
}
