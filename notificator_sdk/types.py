"""Типы ответов API и вебхуков (TypedDict: это обычные dict из json.loads)."""

from __future__ import annotations

from typing import Literal, TypedDict, Union

StateInstance = Literal["notAuthorized", "starting", "authorized"]


class StateResponse(TypedDict):
    stateInstance: StateInstance


class QrResponse(TypedDict):
    """qrCode — в message base64 PNG без префикса; alreadyLogged — номер уже привязан; error — повторить позже."""

    type: Literal["qrCode", "alreadyLogged", "error"]
    message: str


class LogoutResponse(TypedDict):
    isLogout: bool


class CheckWhatsappResponse(TypedDict):
    existsWhatsapp: bool


class SendMessageResponse(TypedDict):
    idMessage: str


class InstanceData(TypedDict):
    idInstance: int
    wid: str  # номер подключения: «996555000111@c.us»
    typeInstance: Literal["whatsapp"]


class SenderData(TypedDict):
    chatId: str
    sender: str
    senderName: str


class TextMessageData(TypedDict):
    textMessage: str


class ExtendedTextMessageData(TypedDict):
    text: str


class _MessageDataBase(TypedDict):
    typeMessage: str  # textMessage, extendedTextMessage, imageMessage, videoMessage, documentMessage, …


class MessageData(_MessageDataBase, total=False):
    textMessageData: TextMessageData  # typeMessage = textMessage
    extendedTextMessageData: ExtendedTextMessageData  # typeMessage = extendedTextMessage
    caption: str  # подпись медиа, если есть (сам файл не передаётся)


class _WebhookBase(TypedDict):
    instanceData: InstanceData
    timestamp: int  # Unix-время, секунды


class IncomingMessageWebhook(_WebhookBase):
    typeWebhook: Literal["incomingMessageReceived"]
    idMessage: str
    senderData: SenderData
    messageData: MessageData


class OutgoingMessageStatusWebhook(_WebhookBase):
    typeWebhook: Literal["outgoingMessageStatus"]
    idMessage: str
    chatId: str
    status: Literal["delivered", "read"]


class StateInstanceChangedWebhook(_WebhookBase):
    typeWebhook: Literal["stateInstanceChanged"]
    stateInstance: StateInstance


class TestWebhook(_WebhookBase):
    """Проверочный вебхук (кнопка «Проверить вебхук» в кабинете)."""

    typeWebhook: Literal["test"]


Webhook = Union[IncomingMessageWebhook, OutgoingMessageStatusWebhook, StateInstanceChangedWebhook, TestWebhook]
