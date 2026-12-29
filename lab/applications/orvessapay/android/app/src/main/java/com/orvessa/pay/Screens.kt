package com.orvessa.pay

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp

@Composable
fun App(model: AppModel) {
    MaterialTheme {
        Surface(Modifier.fillMaxSize()) {
            Column(Modifier.fillMaxSize().safeDrawingPadding().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("OrvessaPay", style = MaterialTheme.typography.headlineSmall)
                model.error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.testTag("error")) }
                when (model.screen) {
                    Screen.SignIn -> SignIn(model)
                    Screen.Code -> Code(model)
                    Screen.Home -> Home(model)
                    Screen.Send -> Send(model)
                    Screen.Support -> Support(model)
                }
            }
        }
    }
}

@Composable
private fun Field(label: String, value: String, tag: String, keyboard: KeyboardType = KeyboardType.Text, secret: Boolean = false, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = keyboard),
        visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
        modifier = Modifier.fillMaxWidth().testTag(tag),
    )
}

@Composable
private fun SignIn(model: AppModel) {
    var phone by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    Field("Mobile number", phone, "phone", KeyboardType.Phone) { phone = it }
    Field("Password", password, "password", KeyboardType.Password, secret = true) { password = it }
    Button(onClick = { model.signIn(phone, password) }, enabled = !model.busy, modifier = Modifier.testTag("sign-in")) { Text("Sign in") }
}

@Composable
private fun Code(model: AppModel) {
    var code by remember { mutableStateOf("") }
    Text("Enter the code we sent to ${model.destination}")
    Field("Code", code, "code", KeyboardType.NumberPassword) { code = it }
    Button(onClick = { model.verify(code) }, enabled = !model.busy, modifier = Modifier.testTag("verify")) { Text("Continue") }
}

@Composable
private fun ColumnScope.Home(model: AppModel) {
    model.profile?.let { Text("Hello, ${it.fullName.substringBefore(' ')}") }
    model.wallet?.let {
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp)) {
                Text("Balance")
                Text("${it.currency} ${it.balance}", style = MaterialTheme.typography.headlineMedium, modifier = Modifier.testTag("balance"))
            }
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(onClick = { model.open(Screen.Send) }, modifier = Modifier.testTag("open-send")) { Text("Send") }
        OutlinedButton(onClick = { model.open(Screen.Support) }, modifier = Modifier.testTag("open-support")) { Text("Help") }
        TextButton(onClick = { model.refresh() }) { Text("Refresh") }
        TextButton(onClick = { model.signOut() }, modifier = Modifier.testTag("sign-out")) { Text("Sign out") }
    }
    val wallet = model.profile?.walletId
    LazyColumn(Modifier.fillMaxWidth().weight(1f).testTag("transactions")) {
        items(model.transactions, key = { it.txId }) { tx ->
            val out = tx.debitWallet == wallet
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Column {
                    Text(tx.type.replace('_', ' ').lowercase().replaceFirstChar { it.uppercase() })
                    Text(tx.createdAt.take(10), style = MaterialTheme.typography.bodySmall)
                }
                Text((if (out) "-" else "+") + tx.amount + if (tx.status == "SUCCESS") "" else " ${tx.status.lowercase()}")
            }
        }
    }
}

@Composable
private fun Send(model: AppModel) {
    var phone by rememberSaveable { mutableStateOf("") }
    var amount by rememberSaveable { mutableStateOf("") }
    var note by rememberSaveable { mutableStateOf("") }
    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        val sent = model.sent
        if (sent != null) {
            Text("Sent ${sent.currency} ${sent.amount}: ${sent.status.lowercase()}", modifier = Modifier.testTag("sent"))
            Button(onClick = { model.open(Screen.Home) }, modifier = Modifier.testTag("done")) { Text("Done") }
        } else {
            Field("Their mobile number", phone, "recipient-phone", KeyboardType.Phone) { phone = it }
            OutlinedButton(onClick = { model.findRecipient(phone) }, enabled = !model.busy, modifier = Modifier.testTag("find")) { Text("Find") }
            model.recipient?.let { to ->
                Text("To ${to.name}", modifier = Modifier.testTag("recipient"))
                if (to.simChangedRecently) {
                    Text("This number moved to a new SIM card in the last 7 days. Make sure you know who you are paying.",
                        color = MaterialTheme.colorScheme.error, modifier = Modifier.testTag("sim-warning"))
                }
                Field("Amount", amount, "amount", KeyboardType.Decimal) { amount = it }
                Field("Note", note, "note") { note = it.take(140) }
                Button(onClick = { model.send(amount, note) }, enabled = !model.busy, modifier = Modifier.testTag("send")) { Text("Send money") }
            }
            Spacer(Modifier.height(4.dp))
            TextButton(onClick = { model.open(Screen.Home) }) { Text("Back") }
        }
    }
}

@Composable
private fun ColumnScope.Support(model: AppModel) {
    var message by remember { mutableStateOf("") }
    LazyColumn(Modifier.fillMaxWidth().weight(1f).testTag("chat")) {
        items(model.chat) { line ->
            Text((if (line.fromCustomer) "You: " else "Ora: ") + line.text, modifier = Modifier.padding(vertical = 4.dp))
        }
    }
    Field("Ask Ora", message, "message") { message = it.take(1900) }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(onClick = { model.ask(message); message = "" }, enabled = !model.busy, modifier = Modifier.testTag("ask")) { Text("Send") }
        TextButton(onClick = { model.open(Screen.Home) }) { Text("Back") }
    }
}
