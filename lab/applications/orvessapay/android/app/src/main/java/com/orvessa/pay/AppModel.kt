package com.orvessa.pay

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import java.math.BigDecimal
import kotlinx.coroutines.launch

enum class Screen { SignIn, Code, Home, Send, Support }

data class ChatLine(val fromCustomer: Boolean, val text: String)

class AppModel(private val api: Api, private val numbers: NumberCheck) : ViewModel() {
    var screen by mutableStateOf(if (api.signedIn) Screen.Home else Screen.SignIn)
        private set
    var busy by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var destination by mutableStateOf("")
        private set
    var profile by mutableStateOf<Profile?>(null)
        private set
    var wallet by mutableStateOf<Wallet?>(null)
        private set
    val transactions = mutableStateListOf<Transaction>()
    var recipient by mutableStateOf<Recipient?>(null)
        private set
    var sent by mutableStateOf<Transaction?>(null)
        private set
    val chat = mutableStateListOf<ChatLine>()
    private var challengeId: String? = null
    private var conversationId: String? = null

    init {
        if (screen == Screen.Home) refresh()
    }

    fun signIn(phone: String, password: String) = act {
        val challenge = api.login(phone.trim(), password)
        challengeId = challenge.challengeId
        destination = challenge.destination
        screen = Screen.Code
    }

    fun verify(code: String) = act {
        api.verify(challengeId ?: throw ApiError(400, "Start the sign-in again"), code.trim())
        challengeId = null
        screen = Screen.Home
        load()
    }

    fun refresh() = act { load() }

    fun open(next: Screen) {
        error = null
        recipient = null
        sent = null
        screen = next
    }

    fun findRecipient(phone: String) = act {
        recipient = numbers.check(phone.trim())
    }

    fun send(amount: String, note: String) = act {
        val to = recipient ?: throw ApiError(400, "Choose who to send to")
        val value = amount.trim().toBigDecimalOrNull()
        if (value == null || value <= BigDecimal.ZERO || value.scale() > 2) throw ApiError(422, "Enter an amount such as 10.50")
        sent = api.transfer(to.phone, value.toPlainString(), note.trim())
        load()
    }

    fun ask(message: String) = act {
        val text = message.trim()
        if (text.isEmpty()) return@act
        chat.add(ChatLine(true, text))
        val reply = api.ask(text, conversationId)
        conversationId = reply.conversationId
        chat.add(ChatLine(false, reply.reply))
    }

    fun signOut() = act {
        api.signOut()
        profile = null
        wallet = null
        transactions.clear()
        chat.clear()
        conversationId = null
        screen = Screen.SignIn
    }

    private suspend fun load() {
        profile = api.profile()
        wallet = api.wallet()
        transactions.clear()
        transactions.addAll(api.transactions())
    }

    private fun act(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        error = null
        viewModelScope.launch {
            try {
                block()
            } catch (failure: ApiError) {
                error = failure.message
                if (failure.status == 401 && !api.signedIn) screen = Screen.SignIn
            } finally {
                busy = false
            }
        }
    }
}
