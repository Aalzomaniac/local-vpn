package com.aalzomaniac.geovpn

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.net.VpnService
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Public
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.wireguard.android.backend.GoBackend
import com.wireguard.android.backend.Tunnel
import com.wireguard.config.Config
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayInputStream
import java.util.UUID

private val BgDark = Color(0xFF0B1120)
private val CardBg = Color(0xFF162032)
private val AccentBlue = Color(0xFF0EA5E9)
private val AccentGreen = Color(0xFF10B981)
private val AccentRed = Color(0xFFEF4444)
private val TextMuted = Color(0xFF94A3B8)

private class GeoTunnel(private val tunnelName: String) : Tunnel {
    override fun getName(): String = tunnelName
    override fun onStateChange(newState: Tunnel.State) {}
}

class MainActivity : ComponentActivity() {
    private lateinit var backend: GoBackend
    private lateinit var repo: ProfileRepository

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
        )
        backend = GoBackend(applicationContext)
        repo = ProfileRepository(applicationContext)

        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    background = BgDark,
                    surface = CardBg,
                    primary = AccentBlue,
                )
            ) {
                GeoVpnRoot(backend = backend, repo = repo)
            }
        }
    }
}

@Composable
private fun GeoVpnRoot(backend: GoBackend, repo: ProfileRepository) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var tab by remember { mutableIntStateOf(0) }
    var profiles by remember { mutableStateOf(repo.loadProfiles()) }
    var activeId by remember { mutableStateOf(repo.getActiveId() ?: profiles.firstOrNull()?.id) }
    var connected by remember { mutableStateOf(false) }
    var activeTunnel by remember { mutableStateOf<GeoTunnel?>(null) }
    var statusMessage by remember { mutableStateOf("Import a WireGuard profile to bypass geo-blocks.") }
    var geo by remember { mutableStateOf<GeoResult?>(null) }
    var checkingGeo by remember { mutableStateOf(false) }

    fun refreshGeo() {
        checkingGeo = true
        scope.launch {
            geo = GeoChecker.check()
            checkingGeo = false
        }
    }

    LaunchedEffect(Unit) {
        refreshGeo()
    }

    fun startTunnel(profile: WgProfile) {
        scope.launch {
            try {
                val parsed = withContext(Dispatchers.IO) {
                    Config.parse(ByteArrayInputStream(profile.configText.toByteArray(Charsets.UTF_8)))
                }
                val t = GeoTunnel(profile.name.replace(Regex("[^A-Za-z0-9_-]"), "-").ifBlank { "geovpn" })
                withContext(Dispatchers.IO) {
                    backend.setState(t, Tunnel.State.UP, parsed)
                }
                activeTunnel = t
                connected = true
                statusMessage = "Connected to ${profile.name} (${profile.country})"
                delay(1500)
                refreshGeo()
            } catch (e: Exception) {
                statusMessage = "Connection failed: ${e.message}"
                connected = false
            }
        }
    }

    fun stopTunnel() {
        scope.launch {
            try {
                activeTunnel?.let { t ->
                    withContext(Dispatchers.IO) {
                        backend.setState(t, Tunnel.State.DOWN, null)
                    }
                }
            } catch (_: Exception) {
            }
            activeTunnel = null
            connected = false
            statusMessage = "Disconnected"
            delay(1000)
            refreshGeo()
        }
    }

    val vpnPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            profiles.firstOrNull { it.id == activeId }?.let { startTunnel(it) }
        } else {
            statusMessage = "VPN permission denied."
        }
    }

    fun onToggleConnect() {
        if (connected) {
            stopTunnel()
            return
        }
        val profile = profiles.firstOrNull { it.id == activeId }
        if (profile == null) {
            statusMessage = "Add a WireGuard .conf profile in the Profiles tab first."
            tab = 1
            return
        }
        val prepIntent = VpnService.prepare(context)
        if (prepIntent != null) {
            vpnPermissionLauncher.launch(prepIntent)
        } else {
            startTunnel(profile)
        }
    }

    Scaffold(
        containerColor = BgDark,
        bottomBar = {
            NavigationBar(containerColor = Color(0xFF0F172A)) {
                NavigationBarItem(
                    selected = tab == 0,
                    onClick = { tab = 0 },
                    icon = { Icon(Icons.Default.Public, contentDescription = "Connect") },
                    label = { Text("Connect") },
                )
                NavigationBarItem(
                    selected = tab == 1,
                    onClick = { tab = 1 },
                    icon = { Icon(Icons.Default.Dns, contentDescription = "Profiles") },
                    label = { Text("Profiles") },
                )
                NavigationBarItem(
                    selected = tab == 2,
                    onClick = { tab = 2 },
                    icon = { Icon(Icons.Default.Info, contentDescription = "Info") },
                    label = { Text("Info") },
                )
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .statusBarsPadding()
                .imePadding()
                .padding(horizontal = 16.dp, vertical = 12.dp)
                .verticalScroll(rememberScrollState()),
        ) {
            when (tab) {
                0 -> ConnectScreen(
                    connected = connected,
                    statusMessage = statusMessage,
                    activeProfile = profiles.firstOrNull { it.id == activeId },
                    geo = geo,
                    checkingGeo = checkingGeo,
                    onToggle = ::onToggleConnect,
                    onRefreshGeo = ::refreshGeo,
                )
                1 -> ProfilesScreen(
                    profiles = profiles,
                    activeId = activeId,
                    onSelect = { id ->
                        activeId = id
                        repo.setActiveId(id)
                    },
                    onAdd = { name, country, conf ->
                        try {
                            Config.parse(ByteArrayInputStream(conf.toByteArray(Charsets.UTF_8)))
                            val p = WgProfile(UUID.randomUUID().toString(), name.ifBlank { "Server" }, country.ifBlank { "Custom" }, conf)
                            val updated = profiles + p
                            profiles = updated
                            activeId = p.id
                            repo.saveProfiles(updated)
                            repo.setActiveId(p.id)
                            "Saved profile '${p.name}'."
                        } catch (e: Exception) {
                            "Invalid WireGuard config: ${e.message}"
                        }
                    },
                    onDelete = { id ->
                        val updated = profiles.filterNot { it.id == id }
                        profiles = updated
                        repo.saveProfiles(updated)
                        if (activeId == id) {
                            activeId = updated.firstOrNull()?.id
                            repo.setActiveId(activeId)
                        }
                    },
                )
                2 -> InfoScreen(
                    onOpenGithub = {
                        context.startActivity(
                            Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/Aalzomaniac/local-vpn"))
                        )
                    }
                )
            }
        }
    }
}

@Composable
private fun ConnectScreen(
    connected: Boolean,
    statusMessage: String,
    activeProfile: WgProfile?,
    geo: GeoResult?,
    checkingGeo: Boolean,
    onToggle: () -> Unit,
    onRefreshGeo: () -> Unit,
) {
    Text("GeoVPN", fontSize = 26.sp, fontWeight = FontWeight.Bold, color = Color.White)
    Text("WIREGUARD GEO-LOCK BYPASS", fontSize = 11.sp, color = AccentBlue, fontWeight = FontWeight.SemiBold)
    Spacer(Modifier.height(24.dp))

    Box(modifier = Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        Button(
            onClick = onToggle,
            shape = CircleShape,
            modifier = Modifier.size(180.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = if (connected) AccentGreen else AccentBlue
            ),
        ) {
            Text(
                if (connected) "DISCONNECT" else "CONNECT",
                fontSize = 18.sp,
                fontWeight = FontWeight.Bold,
                color = Color.White,
            )
        }
    }

    Spacer(Modifier.height(16.dp))
    Text(
        statusMessage,
        color = if (connected) AccentGreen else TextMuted,
        modifier = Modifier.fillMaxWidth(),
    )

    Spacer(Modifier.height(20.dp))
    Card(
        colors = CardDefaults.cardColors(containerColor = CardBg),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp)) {
            Text("Public IP & Country", fontWeight = FontWeight.Bold, color = Color.White)
            Spacer(Modifier.height(6.dp))
            if (checkingGeo) {
                Text("Checking location...", color = TextMuted)
            } else if (geo?.ok == true) {
                Text("IP: ${geo.ip}", color = Color.White)
                Text("Location: ${geo.city}, ${geo.country} (${geo.countryCode})", color = AccentGreen)
                Text("ISP: ${geo.isp}", color = TextMuted, fontSize = 12.sp)
            } else {
                Text(geo?.error ?: "Unavailable", color = TextMuted)
            }
            Spacer(Modifier.height(10.dp))
            OutlinedButton(onClick = onRefreshGeo) {
                Text("Check IP & Country")
            }
        }
    }

    Spacer(Modifier.height(12.dp))
    Card(
        colors = CardDefaults.cardColors(containerColor = CardBg),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp)) {
            Text("Active Profile", fontWeight = FontWeight.Bold, color = Color.White)
            Spacer(Modifier.height(4.dp))
            if (activeProfile != null) {
                Text("${activeProfile.name} [${activeProfile.country}]", color = Color.White)
                Text(
                    if (activeProfile.isFullTunnel) "Full Tunnel (0.0.0.0/0 — Geo-Bypass ON)" else "Split Tunnel",
                    color = if (activeProfile.isFullTunnel) AccentGreen else Color(0xFFF59E0B),
                    fontSize = 12.sp,
                )
            } else {
                Text("No profile selected.", color = TextMuted)
            }
        }
    }
}

@Composable
private fun ProfilesScreen(
    profiles: List<WgProfile>,
    activeId: String?,
    onSelect: (String) -> Unit,
    onAdd: (String, String, String) -> String,
    onDelete: (String) -> Unit,
) {
    val context = LocalContext.current
    var name by remember { mutableStateOf("") }
    var country by remember { mutableStateOf("") }
    var configText by remember { mutableStateOf("") }
    var feedback by remember { mutableStateOf("") }

    val filePicker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            val content = context.contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() } ?: ""
            configText = content
            if (name.isBlank()) name = "Imported"
        }
    }

    Text("Server Profiles", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = Color.White)
    Spacer(Modifier.height(12.dp))

    Card(
        colors = CardDefaults.cardColors(containerColor = CardBg),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Profile Name") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = country, onValueChange = { country = it }, label = { Text("Country (e.g. SG, US)") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(
                value = configText,
                onValueChange = { configText = it },
                label = { Text("WireGuard .conf contents") },
                minLines = 4,
                maxLines = 8,
                modifier = Modifier.fillMaxWidth(),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { filePicker.launch(arrayOf("*/*")) }) {
                    Text("Pick .conf")
                }
                Button(onClick = {
                    feedback = onAdd(name, country, configText)
                    if (feedback.startsWith("Saved")) {
                        name = ""
                        country = ""
                        configText = ""
                    }
                }) {
                    Text("Save Profile")
                }
            }
            if (feedback.isNotBlank()) {
                Text(feedback, color = if (feedback.startsWith("Saved")) AccentGreen else AccentRed, fontSize = 12.sp)
            }
        }
    }

    Spacer(Modifier.height(16.dp))
    profiles.forEach { p ->
        Card(
            colors = CardDefaults.cardColors(containerColor = if (p.id == activeId) Color(0xFF1E3A5F) else CardBg),
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
        ) {
            Row(
                Modifier.fillMaxWidth().padding(12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("${p.name} [${p.country}]", fontWeight = FontWeight.Bold, color = Color.White)
                    Text(
                        if (p.isFullTunnel) "Full Tunnel (Geo-Bypass)" else "Split Tunnel",
                        color = if (p.isFullTunnel) AccentGreen else TextMuted,
                        fontSize = 12.sp,
                    )
                }
                TextButton(onClick = { onSelect(p.id) }) { Text("Use") }
                TextButton(onClick = { onDelete(p.id) }) { Text("Delete", color = AccentRed) }
            }
        }
    }
}

@Composable
private fun InfoScreen(onOpenGithub: () -> Unit) {
    Text("Info", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = Color.White)
    Spacer(Modifier.height(12.dp))
    Card(
        colors = CardDefaults.cardColors(containerColor = CardBg),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("GeoVPN v${BuildConfig.VERSION_NAME}", fontWeight = FontWeight.Bold, color = Color.White)
            Text("Creators: Aalzomaniac + Gemini", color = TextMuted)
            Text(
                "Uses the official WireGuard Android GoBackend tunnel library. Run server/setup-wireguard.sh on your VPS (Oracle Cloud Always Free / Hetzner / Vultr / DigitalOcean) and import android.conf here.",
                color = TextMuted,
                fontSize = 13.sp,
            )
            Button(onClick = onOpenGithub) {
                Text("Open GitHub Repository")
            }
        }
    }
}
