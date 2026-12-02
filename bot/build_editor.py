"""Manipulation de la configuration du build par les commandes Discord.

Chaque fonction prend le document brut (dict) et le modifie. La validation
complète est faite par `blueprint.save_build` avant l'écriture en base : une
commande invalide ne casse donc jamais la configuration existante.
"""

from __future__ import annotations

from typing import Any

from .blueprint import BuildError, slugify


def section(data: dict, name: str) -> list:
    value = data.setdefault(name, [])
    if not isinstance(value, list):
        raise BuildError(f"Section `{name}` corrompue.")
    return value


def _find(items: list[dict], ref: str) -> dict | None:
    ref = str(ref).strip()
    lowered = ref.lower()
    for item in items:
        if str(item.get("key", "")).lower() == lowered:
            return item
        if str(item.get("name", "")).lower() == lowered:
            return item
    return None


def _find_index(items: list[dict], ref: str) -> int:
    ref = str(ref).strip()
    lowered = ref.lower()
    for index, item in enumerate(items):
        if str(item.get("key", "")).lower() == lowered:
            return index
        if str(item.get("name", "")).lower() == lowered:
            return index
    return -1


def find_role(data: dict, ref: str) -> dict | None:
    return _find(section(data, "roles"), ref)


def find_category(data: dict, ref: str) -> dict | None:
    return _find(section(data, "categories"), ref)


def find_channel(data: dict, ref: str) -> tuple[dict, dict] | None:
    """Retourne (catégorie, salon) pour une clé/nom de salon."""
    for category in section(data, "categories"):
        channels = category.setdefault("channels", [])
        found = _find(channels, ref)
        if found is not None:
            return category, found
    return None


def find_message(data: dict, ref: str) -> dict | None:
    return _find(section(data, "messages"), ref)


def find_menu(data: dict, ref: str) -> dict | None:
    return _find(section(data, "role_menus"), ref)


def find_emoji(data: dict, ref: str) -> dict | None:
    return _find(section(data, "emojis"), ref)


def find_automod(data: dict, ref: str) -> dict | None:
    return _find(section(data, "automod"), ref)


def _unique_key(items: list[dict], base: str) -> str:
    existing = {str(i.get("key")) for i in items}
    key = slugify(base)
    candidate = key
    index = 2
    while candidate in existing:
        candidate = f"{key}-{index}"
        index += 1
    return candidate


# ── rôles ────────────────────────────────────────────────────────────────
def add_role(data: dict, name: str, **kwargs: Any) -> dict:
    roles = section(data, "roles")
    if _find(roles, name):
        raise BuildError(f"Le rôle `{name}` existe déjà dans le build.")
    role = {"key": _unique_key(roles, name), "name": name, **kwargs}
    roles.append(role)
    return role


def remove_role(data: dict, ref: str) -> dict:
    roles = section(data, "roles")
    index = _find_index(roles, ref)
    if index < 0:
        raise BuildError(f"Rôle `{ref}` introuvable dans le build.")
    return roles.pop(index)


# ── catégories / salons ──────────────────────────────────────────────────
def add_category(data: dict, name: str) -> dict:
    categories = section(data, "categories")
    if _find(categories, name):
        raise BuildError(f"La catégorie `{name}` existe déjà dans le build.")
    category = {"key": _unique_key(categories, name), "name": name, "channels": []}
    categories.append(category)
    return category


def remove_category(data: dict, ref: str) -> dict:
    categories = section(data, "categories")
    index = _find_index(categories, ref)
    if index < 0:
        raise BuildError(f"Catégorie `{ref}` introuvable dans le build.")
    return categories.pop(index)


def set_category_permission(
    data: dict, category_ref: str, target: str, permissions: dict[str, bool]
) -> dict:
    category = find_category(data, category_ref)
    if category is None:
        raise BuildError(f"Catégorie `{category_ref}` introuvable dans le build.")
    perms = category.setdefault("permissions", {})
    current = perms.setdefault(target, {})
    current.update(permissions)
    return category


def clear_category_permissions(data: dict, category_ref: str, target: str | None = None) -> dict:
    category = find_category(data, category_ref)
    if category is None:
        raise BuildError(f"Catégorie `{category_ref}` introuvable dans le build.")
    if target is None:
        category["permissions"] = {}
    else:
        category.get("permissions", {}).pop(target, None)
    return category


def add_channel(data: dict, category_ref: str, name: str, kind: str = "text", **kwargs: Any) -> dict:
    category = find_category(data, category_ref)
    if category is None:
        raise BuildError(f"Catégorie `{category_ref}` introuvable. Crée-la avec `!build category add`.")
    channels = category.setdefault("channels", [])
    if _find(channels, name):
        raise BuildError(f"Le salon `{name}` existe déjà dans cette catégorie.")
    channel = {"key": _unique_key(channels, name), "name": name, "type": kind, **kwargs}
    channels.append(channel)
    return channel


def remove_channel(data: dict, ref: str) -> dict:
    found = find_channel(data, ref)
    if found is None:
        raise BuildError(f"Salon `{ref}` introuvable dans le build.")
    category, channel = found
    category["channels"].remove(channel)
    return channel


def set_permission(data: dict, channel_ref: str, target: str, permissions: dict[str, bool]) -> dict:
    found = find_channel(data, channel_ref)
    if found is None:
        raise BuildError(f"Salon `{channel_ref}` introuvable dans le build.")
    _, channel = found
    perms = channel.setdefault("permissions", {})
    current = perms.setdefault(target, {})
    current.update(permissions)
    return channel


def clear_permissions(data: dict, channel_ref: str, target: str | None = None) -> dict:
    found = find_channel(data, channel_ref)
    if found is None:
        raise BuildError(f"Salon `{channel_ref}` introuvable dans le build.")
    _, channel = found
    if target is None:
        channel["permissions"] = {}
    else:
        channel.get("permissions", {}).pop(target, None)
    return channel


# ── réglages ─────────────────────────────────────────────────────────────
def set_setting(data: dict, name: str, value: str) -> None:
    settings = data.setdefault("settings", {})
    settings[name] = value


def set_server(data: dict, **kwargs: str) -> None:
    server = data.setdefault("server", {})
    for key, value in kwargs.items():
        if value:
            server[key] = value
        else:
            server.pop(key, None)


# ── messages ─────────────────────────────────────────────────────────────
def add_message(data: dict, channel: str, title: str, description: str, **kwargs: Any) -> dict:
    messages = section(data, "messages")
    message = {
        "key": _unique_key(messages, title or f"message-{len(messages) + 1}"),
        "channel": channel,
        "title": title,
        "description": description,
        **kwargs,
    }
    messages.append(message)
    return message


def remove_message(data: dict, ref: str) -> dict:
    messages = section(data, "messages")
    index = _find_index(messages, ref)
    if index < 0:
        raise BuildError(f"Message `{ref}` introuvable dans le build.")
    return messages.pop(index)


# ── menus de rôles ───────────────────────────────────────────────────────
def add_menu(data: dict, channel: str, title: str, description: str, roles: list[str]) -> dict:
    menus = section(data, "role_menus")
    menu = {
        "key": _unique_key(menus, title or f"menu-{len(menus) + 1}"),
        "channel": channel,
        "title": title,
        "description": description,
        "roles": roles,
    }
    menus.append(menu)
    return menu


def remove_menu(data: dict, ref: str) -> dict:
    menus = section(data, "role_menus")
    index = _find_index(menus, ref)
    if index < 0:
        raise BuildError(f"Menu `{ref}` introuvable dans le build.")
    return menus.pop(index)


# ── emojis ───────────────────────────────────────────────────────────────
def add_emoji(data: dict, name: str, image: str) -> dict:
    emojis = section(data, "emojis")
    if _find(emojis, name):
        raise BuildError(f"L'emoji `{name}` existe déjà dans le build.")
    emoji = {"key": _unique_key(emojis, name), "name": name, "image": image}
    emojis.append(emoji)
    return emoji


def remove_emoji(data: dict, ref: str) -> dict:
    emojis = section(data, "emojis")
    index = _find_index(emojis, ref)
    if index < 0:
        raise BuildError(f"Emoji `{ref}` introuvable dans le build.")
    return emojis.pop(index)


# ── automod ──────────────────────────────────────────────────────────────
def add_automod(data: dict, name: str, **kwargs: Any) -> dict:
    rules = section(data, "automod")
    if _find(rules, name):
        raise BuildError(f"La règle AutoMod `{name}` existe déjà dans le build.")
    rule = {"key": _unique_key(rules, name), "name": name, **kwargs}
    rules.append(rule)
    return rule


def remove_automod(data: dict, ref: str) -> dict:
    rules = section(data, "automod")
    index = _find_index(rules, ref)
    if index < 0:
        raise BuildError(f"Règle AutoMod `{ref}` introuvable dans le build.")
    return rules.pop(index)