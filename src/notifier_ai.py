# src/notifier_ai.py
import html
import time
import logging
from typing import List, Dict, Optional
from dataclasses import dataclass
import requests

from .alert_state import LastStateStore

logger = logging.getLogger(__name__)


@dataclass
class TelegramConfig:
    bot_token: str
    chat_id: str
    cooldown_minutes: int = 15
    state_file: str = ""


class TelegramNotifierAI:
    def __init__(self, config: TelegramConfig):
        self.config = config
        self._last_sent: Dict[str, float] = {}
        self._state_store = LastStateStore(config.state_file or None)

    @staticmethod
    def _esc(value) -> str:
        """Escapa texto dinámico para parse_mode HTML de Telegram."""
        return html.escape(str(value), quote=False)

    def _check_cooldown(self, key: str) -> bool:
        if key in self._last_sent:
            elapsed = time.time() - self._last_sent[key]
            if elapsed < self.config.cooldown_minutes * 60:
                return False
        return True

    def _pin_message(self, message_id: int) -> None:
        """Fija un mensaje en el chat (best-effort, no rompe el flujo)."""
        try:
            url = f"https://api.telegram.org/bot{self.config.bot_token}/pinChatMessage"
            payload = {
                "chat_id": self.config.chat_id,
                "message_id": message_id,
                "disable_notification": False,
            }
            resp = requests.post(url, json=payload, timeout=15)
            if not resp.ok:
                logger.warning(f"Telegram pin failed ({resp.status_code}): {resp.text[:200]}")
        except Exception as e:
            logger.warning(f"Telegram pin failed: {e}")

    def _send_message(
        self,
        message: str,
        key: str = "default",
        state_fingerprint: Optional[Dict] = None,
        state_extra: Optional[Dict] = None,
        parse_mode: str = "HTML",
        reply_to_message_id: Optional[int] = None,
        pin: bool = False,
    ) -> bool:
        """Envía un mensaje; si se indican extras de estado, guarda también su message_id.

        ``reply_to_message_id`` usa ``reply_parameters`` de Telegram: la
        recuperación queda visualmente como respuesta a la alerta de falla y
        Telegram genera el enlace al mensaje citado.
        ``pin`` fija el mensaje enviado (para alertas críticas de infraestructura).
        """
        # Dedup por estado: si la condición no cambió, no se re-envía.
        if state_fingerprint is not None:
            if not self._state_store.should_send(key, state_fingerprint):
                logger.debug(f"State unchanged for {key}, skipping duplicate alert")
                return False
        elif not self._check_cooldown(key):
            logger.debug(f"Cooldown active for {key}")
            return False

        try:
            url = f"https://api.telegram.org/bot{self.config.bot_token}/sendMessage"
            payload = {
                "chat_id": self.config.chat_id,
                "text": message,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True,
            }
            if reply_to_message_id is not None:
                payload["reply_parameters"] = {"message_id": reply_to_message_id}

            resp = requests.post(url, json=payload, timeout=30)
            resp.raise_for_status()

            message_id = None
            try:
                body = resp.json()
                if body.get("ok"):
                    message_id = (body.get("result") or {}).get("message_id")
            except (ValueError, TypeError, AttributeError) as exc:
                logger.debug("Telegram no devolvió message_id para %s: %s", key, exc)

            self._last_sent[key] = time.time()
            if state_fingerprint is not None:
                extra = dict(state_extra or {})
                if message_id is not None:
                    extra["message_id"] = message_id
                self._state_store.record(key, state_fingerprint, **extra)
            if pin and message_id is not None:
                self._pin_message(message_id)
            logger.info(f"Telegram message sent: {key}")
            return True

        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False

    def send_anomaly_alert(
        self,
        olt_name: str,
        pon_port: str,
        onu_index: str,
        onu_serial: str,
        anomaly_type: str,
        current_power: float,
        avg_power: float,
        trend: float,
        predicted_time: Optional[float] = None,
        message: str = "",
        # Enriched fields
        client_name: str = "",
        client_address: str = "",
        zone: str = "",
        node: str = "",
        affected_count: int = 0,
        affected_names: Optional[List[str]] = None,
    ) -> bool:

        emoji_map = {
            "total_failure": "🔴",
            "sudden_drop": "🟠",
            "gradual_degradation": "🟡",
            "recovery": "🟢",
        }
        emoji = emoji_map.get(anomaly_type, "⚪")
        is_recovery = anomaly_type == "recovery"
        key = f"anomaly:{onu_serial or onu_index}"
        # Solo cambia la alerta si cambia la condición del equipo.
        fingerprint = {"anomaly_type": anomaly_type}

        separator = "━━━━━━━━━━━━━━━━"
        lines = []

        # Header with zone if available
        if zone:
            if is_recovery:
                lines.append(f"🟢 <b>RECUPERACIÓN ZONA {self._esc(zone)}</b>")
            else:
                lines.append(f"{emoji} <b>FALLA ZONA {self._esc(zone)}</b>")
            lines.append(separator)
        else:
            if is_recovery:
                lines.append(f"✅ <b>EQUIPO RECUPERADO</b>")
            else:
                lines.append(
                    f"{emoji} <b>ANOMALÍA DETECTADA - {self._esc(anomaly_type.upper())}</b>"
                )
            lines.append(separator)

        # Client info
        if client_name:
            lines.append(f"<b>Cliente:</b> {self._esc(client_name)}")
        if client_address:
            lines.append(f"<b>Dirección:</b> {self._esc(client_address)}")
        if node:
            lines.append(f"<b>Nodo:</b> {self._esc(node)}")
        if client_name or client_address or node:
            lines.append("")

        # Equipment info
        lines.append(f"<b>OLT:</b> {self._esc(olt_name)} | <b>PON:</b> {self._esc(pon_port)}")
        lines.append(f"<b>ONU:</b> <code>{self._esc(onu_serial)}</code>")
        lines.append("")

        # Power metrics
        lines.append(f"<b>Potencia actual:</b> <code>{current_power:.1f} dBm</code>")
        lines.append(f"<b>Potencia promedio:</b> <code>{avg_power:.1f} dBm</code>")
        lines.append(f"<b>Tendencia:</b> <code>{trend:.2f} dB/h</code>")

        if predicted_time:
            lines.append(f"<b>Falla estimada en:</b> ~{predicted_time:.0f} horas")

        # Affected clients in same PON
        if affected_count > 0:
            lines.append("")
            lines.append(f"<b>Clientes afectados en PON:</b> {affected_count}")
            if affected_names:
                for name in affected_names[:10]:
                    lines.append(f"  - {self._esc(name)}")
                if affected_count > 10:
                    lines.append(f"  ... y {affected_count - 10} más")

        if message:
            lines.append(f"\n{self._esc(message)}")

        lines.append(f"\n⏰ <code>{time.strftime('%H:%M')}</code>")

        return self._send_message(
            "\n".join(lines),
            key=key,
            state_fingerprint=fingerprint,
        )

    def send_ai_prediction(
        self,
        olt_name: str,
        pon_port: str,
        onu_index: str,
        onu_serial: str,
        confidence: float,
        hours_to_failure: float,
        current_power: float,
        client_name: str = "",
        client_address: str = "",
        zone: str = "",
    ) -> bool:

        key = f"prediction:{onu_serial or onu_index}"
        # Bandas de 6h: solo re-alerta cuando la falla estimada empeora de forma
        # significativa (ej. ~18h -> ~12h -> ~6h), evitando spam por micro-cambios.
        band = int(hours_to_failure // 6)
        fingerprint = {"hours_band": band}

        separator = "━━━━━━━━━━━━━━━━"
        lines = []
        if zone:
            lines.append(f"🤖 <b>PREDICCIÓN IA - Zona {self._esc(zone)}</b>")
        else:
            lines.append("🤖 <b>PREDICCIÓN IA</b>")
        lines.append(separator)

        if client_name:
            lines.append(f"<b>Cliente:</b> {self._esc(client_name)}")
        if client_address:
            lines.append(f"<b>Dirección:</b> {self._esc(client_address)}")
        if client_name or client_address:
            lines.append("")

        lines.append(f"<b>ONU:</b> <code>{self._esc(onu_serial)}</code> en {self._esc(olt_name)}:{self._esc(pon_port)}")
        lines.append(f"<b>Potencia actual:</b> <code>{current_power:.1f} dBm</code>")
        lines.append(f"<b>Confianza:</b> <code>{confidence * 100:.0f}%</code>")
        lines.append(f"<b>Tiempo estimado hasta falla:</b> <code>~{hours_to_failure:.0f} horas</code>")
        lines.append("")
        lines.append("Acción recomendada: Revisar fibra óptica")
        lines.append(f"\n⏰ <code>{time.strftime('%H:%M')}</code>")

        return self._send_message(
            "\n".join(lines),
            key=key,
            state_fingerprint=fingerprint,
        )

    def send_ping_alert(
        self,
        host_name: str,
        host_ip: str,
        host_type: str,
        status: str,
        downtime_seconds: float,
        avg_latency: float = 0,
    ) -> bool:
        key = f"ping:{host_name}"
        separator = "━━━━━━━━━━━━━━━━"

        if status == "down":
            fingerprint = {"status": "down"}
            if not self._state_store.should_send(key, fingerprint):
                logger.debug(f"Host {host_name} ya reportado caido, omitiendo")
                return False

            minutes = max(1, int(downtime_seconds // 60))
            lines = [
                "🔴 <b>HOST CAÍDO</b>",
                separator,
                f"<b>Nombre:</b> {self._esc(host_name)}",
                f"<b>IP:</b> <code>{self._esc(host_ip)}</code>",
                f"<b>Tipo:</b> {self._esc(host_type)}",
                "<b>Estado:</b> ❌ SIN RESPUESTA",
                f"<b>Tiempo caído:</b> {minutes} min",
                "<b>Causa probable:</b> Perdida de conectividad del equipo "
                "(posible corte de energia, fallo del enlace o del dispositivo)",
                separator,
                "⚠️ <i>Verificar energia, enlace y estado del equipo</i>",
                f"⏰ <code>{time.strftime('%H:%M')}</code>",
                "🤖 Generado por el agente IA",
            ]
            return self._send_message(
                "\n".join(lines),
                key=key,
                state_fingerprint=fingerprint,
                state_extra={"down_since": time.time()},
            )

        fingerprint = {"status": "up"}
        if not self._state_store.should_send(key, fingerprint):
            logger.debug(f"Host {host_name} ya reportado recuperado, omitiendo")
            return False

        entry = self._state_store.get(key)
        down_since = (entry or {}).get("down_since")
        if downtime_seconds <= 0 and down_since:
            downtime_seconds = time.time() - down_since
        minutes = max(1, int(downtime_seconds // 60))

        lines = [
            "🟢 <b>HOST RECUPERADO</b>",
            separator,
            f"<b>Nombre:</b> {self._esc(host_name)}",
            f"<b>IP:</b> <code>{self._esc(host_ip)}</code>",
            f"<b>Tipo:</b> {self._esc(host_type)}",
            "<b>Estado:</b> ✅ RESPONDIENDO",
            f"<b>Tiempo caído total:</b> {minutes} min",
        ]
        if avg_latency:
            lines.append(f"<b>Latencia:</b> {self._esc(f'{avg_latency:.1f}')} ms")
        lines += [
            "<b>Causa probable:</b> El equipo volvió a responder tras la caída detectada",
            separator,
            "✅ <i>Conectividad restablecida</i>",
            f"⏰ <code>{time.strftime('%H:%M')}</code>",
            "🤖 Generado por el agente IA",
        ]
        return self._send_message(
            "\n".join(lines), key=key, state_fingerprint=fingerprint
        )

    def send_area_alert(
        self,
        kind: str,
        name: str,
        olt_names: List[str],
        affected: Optional[List[Dict]] = None,
        total: int = 0,
        down: int = 0,
        recovery: Optional[Dict] = None,
        pin: bool = False,
        scope_detail: str = "",
        names: Optional[List[str]] = None,
    ) -> bool:
        """Alerta agregada por NAP/OLT o por interfaz PON/UPLINK GE.

        ``kind`` identifica el tipo de zona (NAP/OLT) o de infraestructura
        (PON/UPLINK GE). Con ``recovery`` se emite la recuperación; sin él,
        la caída. El dedup y el ``message_id`` los gestiona ``_send_message``.
        """
        e = self._esc
        affected = affected or []
        names = names or []
        olt = olt_names[0] if olt_names else ""
        is_iface = kind in ("PON", "UPLINK GE")
        # Las zonas conservan la clave histórica fault:<scope>:<olt>:<label>
        # para que la recuperación pueda citar el mensaje de la caída.
        key = (f"fault:{kind.lower()}:{name}" if is_iface
               else f"fault:{kind.lower()}:{olt}:{name}")
        fp = {"status": "recovery" if recovery is not None else "down"}

        if recovery is not None:
            if is_iface:
                lines = [
                    f"✅ <b>RECUPERADO - {e(kind)}: {e(name)}</b>",
                    "",
                    f"🕐 Caída: {e(recovery.get('started_at', '?'))}",
                    f"🕐 Recuperación: {e(recovery.get('ended_at', '?'))}",
                    f"⏱️ Duración: {e(recovery.get('duration_human', '?'))}",
                ]
                extra = ({"down_since": recovery["down_since"]}
                         if recovery.get("down_since") else {})
                return self._send_message("\n".join(lines), key,
                                          state_fingerprint=fp, state_extra=extra,
                                          pin=pin)

            # NAP/OLT: recuperación con duración y cita al mensaje de falla.
            entry = self._state_store.get(key) or {}
            down_since = recovery.get("down_since") or entry.get("down_since")
            duration_minutes = recovery.get("duration_minutes") or 0
            if duration_minutes <= 0 and down_since:
                duration_minutes = max(1, int((time.time() - down_since) // 60))
            is_broadcast = kind.upper() == "OLT"
            title = (f"🟢 <b>BROADCAST RECUPERADO - OLT {e(olt)}</b>" if is_broadcast
                     else f"🟢 <b>NAP RECUPERADO - {e(name)}</b>")
            lines = [title, "━━━━━━━━━━━━━━━━"]
            if not is_broadcast:
                lines.append(f"<b>OLT:</b> {e(olt)}")
            lines.extend([
                f"<b>Duración caída:</b> {max(1, duration_minutes)} min",
                "",
                "<b>Causa probable:</b> El segmento volvió a la normalidad tras la caída detectada",
                "",
                "✅ <i>Estado normal</i>",
                f"⏰ <code>{time.strftime('%H:%M')}</code>",
                "🤖 Generado por el agente IA",
            ])
            reply_to = entry.get("message_id")
            if not isinstance(reply_to, int) or reply_to <= 0:
                reply_to = None  # falla anterior al cambio: se envía aislado
            extra = {"down_since": down_since} if down_since else {}
            if reply_to is None:
                return self._send_message("\n".join(lines), key,
                                          state_fingerprint=fp, state_extra=extra,
                                          pin=pin)
            sent = self._send_message("\n".join(lines), key,
                                      state_fingerprint=fp, state_extra=extra,
                                      reply_to_message_id=reply_to, pin=pin)
            if not sent:
                # El mensaje citado pudo borrarse; la recuperación no se pierde.
                logger.warning("No se pudo responder al mensaje de falla %s (%s); "
                               "reenviando la recuperación como mensaje independiente",
                               reply_to, key)
                sent = self._send_message("\n".join(lines), key,
                                          state_fingerprint=fp, state_extra=extra,
                                          pin=pin)
            return sent

        if is_iface:
            icon = "🟥" if kind == "UPLINK GE" else "🚨"
            titulo = ("CORTE / ENLACE TRONCAL CAIDO" if kind == "UPLINK GE"
                      else "CORTE DE FIBRA / PON CAIDO")
            lines = [
                f"{icon} <b>{titulo}</b>",
                "",
                f"📡 OLT/Equipo: {e(', '.join(olt_names) if olt_names else 'N/D')}",
                f"🔌 Puerto: {e(name)}",
                "⚠️ Estado: DOWN (sin senal/trafico)",
                "",
                "⚡ Alerta de infraestructura de alta prioridad.",
            ]
        else:
            is_broadcast = kind.upper() == "OLT"
            header = (f"🔴 <b>BROADCAST - OLT {e(olt)}</b>" if is_broadcast
                      else f"🔴 <b>FALLA NAP {e(name)}</b>")
            lines = [header, "━━━━━━━━━━━━━━━━"]
            if not is_broadcast:
                lines.append(f"<b>OLT:</b> {e(olt)}")
            if scope_detail:
                lines.append(f"<b>Alcance:</b> {e(scope_detail)}")
            lines.append(f"<b>Clientes caídos:</b> {down} / {total}")
            affected_lines = []
            for a in affected:
                if isinstance(a, dict):
                    nm = a.get("name") or a.get("nombre") or a.get("serial") or ""
                    addr = a.get("address") or a.get("direccion") or ""
                else:
                    nm, addr = str(a), ""
                if nm:
                    affected_lines.append(
                        f"  - {e(nm)}{' — ' + e(addr) if addr else ''}")
            shown = affected_lines or [f"  - {e(n)}" for n in names]
            if shown:
                lines.extend(["", "Afectados:"])
                lines.extend(shown[:8])
                shown_count = len(affected_lines) if affected_lines else len(names)
                if shown_count > 8:
                    lines.append(f"  ... y {shown_count - 8} más")
            lines.extend([
                "",
                "<b>Causa probable:</b> Falla detectada en zona/NAP; posible corte de fibra, caída de equipos o pérdida de conectividad en el segmento",
                "",
                "⚠️ <i>Verificar zona/NAP y fibra óptica</i>",
                f"⏰ <code>{time.strftime('%H:%M')}</code>",
                "🤖 Generado por el agente IA",
            ])
        return self._send_message("\n".join(lines), key, state_fingerprint=fp,
                                  state_extra={"down_since": time.time()}, pin=pin)

    def send_daily_summary(self, stats: Dict) -> bool:

        lines = [
            f"📊 <b>RESUMEN DIARIO - {time.strftime('%d/%m/%Y')}</b>",
            "",
            f"<b>OLTs monitoreadas:</b> {self._esc(stats.get('olt_count', 0))}",
            f"<b>ONUs activas:</b> {self._esc(stats.get('onu_count', 0))}",
            f"<b>Clientes en base:</b> {self._esc(stats.get('client_count', 0))}",
            f"<b>Anomalías detectadas:</b> {self._esc(stats.get('anomaly_count', 0))}",
            f"<b>Predicciones IA:</b> {self._esc(stats.get('prediction_count', 0))}",
            "",
            "Por tipo:",
        ]

        by_type = stats.get("by_type", {})
        for atype, count in by_type.items():
            lines.append(f"  - {self._esc(atype)}: {self._esc(count)}")

        if stats.get("zones_affected"):
            lines.append("")
            lines.append("Zonas afectadas:")
            for z in stats["zones_affected"][:5]:
                lines.append(f"  - {self._esc(z)}")

        lines.append(f"\n⏰ <code>{time.strftime('%H:%M')}</code>")

        return self._send_message("\n".join(lines), key="daily_summary")

    def send_system_status(self, status: str, details: str = "") -> bool:

        if status == "healthy":
            title = "✅ <b>ESTADO DEL SISTEMA</b>"
        else:
            title = "⚠️ <b>ADVERTENCIA - ESTADO DEL SISTEMA</b>"

        lines = [
            title,
            "",
            f"<b>Estado:</b> {self._esc(status)}",
        ]

        if details:
            lines.append(f"<b>Detalles:</b> {self._esc(details)}")

        lines.append(f"\n⏰ <code>{time.strftime('%H:%M')}</code>")

        return self._send_message("\n".join(lines), key="system_status")

    def send_llm_alert(self, title: str, severity: str = "warning",
                       message: str = "", dedup_key: Optional[str] = None,
                       state_fingerprint: Optional[Dict] = None,
                       extra: Optional[Dict] = None) -> bool:
        """Generic alert produced by the LLM agent.

        Si se proveen `dedup_key` + `state_fingerprint`, se aplica dedup por
        estado persistente: la alerta solo se re-envía cuando la condición
        cambia (sobrevive reinicios). Sin dedup_key cae en cooldown en memoria
        (comportamiento original).
        """
        extra = extra or {}
        emoji = {
            "critical": "🔴",
            "warning": "🟠",
            "info": "ℹ️",
        }.get(severity, "🤖")

        # Detectar evento host down/up para usar formato compacto unificado
        title_lower = (title or "").lower()
        is_host_down = "host_down" in title_lower or (
            state_fingerprint and state_fingerprint.get("status") == "down"
        )
        is_host_up = "host_up" in title_lower or (
            state_fingerprint and state_fingerprint.get("status") == "up"
        )

        if is_host_down or is_host_up:
            host_name = extra.get("host_name") or extra.get("device_id") or title.replace("host_down —", "").replace("host_up —", "").strip()
            host_ip = extra.get("host_ip", "N/D")
            host_type = extra.get("host_type", "equipo")
            downtime_seconds = extra.get("downtime_seconds", 0)
            minutes = max(1, int(downtime_seconds // 60)) if downtime_seconds > 0 else 1
            separator = "━━━━━━━━━━━━━━━━"

            if is_host_down:
                lines = [
                    "🔴 <b>HOST CAÍDO</b>",
                    separator,
                    f"<b>Nombre:</b> {self._esc(host_name)}",
                    f"<b>IP:</b> <code>{self._esc(host_ip)}</code>",
                    f"<b>Tipo:</b> {self._esc(host_type)}",
                    "<b>Estado:</b> ⛔ SIN RESPUESTA",
                    f"<b>Tiempo caído:</b> {minutes} min",
                    f"<b>Causa probable:</b> El enlace o equipo dejó de responder; posible caída de enlace, corte de energía o fallo de hardware",
                    separator,
                    "⚠️ <i>Verificar conectividad</i>",
                    f"⏰ <code>{time.strftime('%H:%M')}</code>",
                    "🤖 Generado por el agente IA",
                ]
                state_extra = {"down_since": extra.get("down_since") or time.time()}
            else:
                lines = [
                    "🟢 <b>HOST RECUPERADO</b>",
                    separator,
                    f"<b>Nombre:</b> {self._esc(host_name)}",
                    f"<b>IP:</b> <code>{self._esc(host_ip)}</code>",
                    f"<b>Tipo:</b> {self._esc(host_type)}",
                    "<b>Estado:</b> ✅ RESPONDIENDO",
                    f"<b>Tiempo caído:</b> {minutes} min",
                    f"<b>Causa probable:</b> El equipo volvió a responder tras la caída detectada",
                    separator,
                    "✅ <i>Conectividad restablecida</i>",
                    f"⏰ <code>{time.strftime('%H:%M')}</code>",
                    "🤖 Generado por el agente IA",
                ]
                state_extra = {"down_since": None}

            return self._send_message(
                "\n".join(lines),
                key=dedup_key or f"ping:{host_name}",
                state_fingerprint=state_fingerprint,
                state_extra=state_extra,
            )

        lines = [f"{emoji} <b>{self._esc(title)}</b>", ""]
        if message:
            lines.append(self._esc(message))
        lines.append(f"\n⏰ <code>{time.strftime('%H:%M')}</code>")
        lines.append("🤖 Generado por el agente IA")

        return self._send_message(
            "\n".join(lines),
            key=dedup_key or f"llm_{title[:40]}_{severity}",
            state_fingerprint=state_fingerprint,
        )

    def send_action_approval(self, action_id: str, message: str,
                             timeout_seconds: int = 300) -> Optional[int]:
        """Envía solicitud de aprobación con botones inline (Confirmar/Rechazar).

        Devuelve el message_id o None si falla.
        """
        try:
            url = f"https://api.telegram.org/bot{self.config.bot_token}/sendMessage"
            payload = {
                "chat_id": self.config.chat_id,
                "text": message,
                "disable_web_page_preview": True,
                "reply_markup": {
                    "inline_keyboard": [[
                        {
                            "text": "✅ Confirmar",
                            "callback_data": f"approve:{action_id}",
                        },
                        {
                            "text": "❌ Rechazar",
                            "callback_data": f"deny:{action_id}",
                        },
                    ]]
                },
            }
            resp = requests.post(url, json=payload, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            if data.get("ok") and data.get("result"):
                self._last_sent[f"approval_{action_id}"] = time.time()
                return data["result"].get("message_id")
            return None
        except Exception as e:
            logger.error(f"Failed to send approval request: {e}")
            return None