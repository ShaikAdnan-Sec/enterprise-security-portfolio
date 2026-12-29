package com.orvessa.pay

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import java.math.BigDecimal
import java.util.UUID
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.launch

enum class Screen { SignIn, Code, Home, Send, Support }

data class ChatLine(val fromCustomer: Boolean, val text: String)

private val AMOUNT = Regex("^[0-9]{1,9}([.,][0-9]{1,2})?$")

fun parseAmount(text: String): String? {
    val cleaned = text.trim()
    if (!AMOUNT.matches(cleaned)) return null
    val value = BigDecimal(cleaned.replace(',', '.'))
    return if (value > BigDecimal.ZERO) value.setScale(2).toPlainString() else null
}

class TransferDraft(private val newKey: () -> String = { UUID.randomUUID().toString() }) {
    private var details: Triple<String, String, String>? = null
    private var key: String? = null

    fun keyFor(phone: String, amount: String, note: String): String {
        val now = Triple(phone, amount, note)
        if (now != details || key == null) {
            details = now
            key = newKey()
        }
        return key!!
    }

    fun done() {
        details = null
        key = null
    }
}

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
    private val draft = TransferDraft()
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
        draft.done()
        recipient = numbers.check(phone.trim())
    }

    fun send(amount: String, note: String) = act {
        val to = recipient ?: throw ApiError(400, "Choose who to send to")
        val value = parseAmount(amount) ?: throw ApiError(422, "Enter an amount such as 10.50")
        val text = note.trim()
        sent = api.transfer(to.phone, value, text, draft.keyFor(to.phone, value, text))
        draft.done()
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
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: Exception) {
                error = "Something went wrong. Please try again."
            } finally {
                busy = false
            }
        }
    }
}
