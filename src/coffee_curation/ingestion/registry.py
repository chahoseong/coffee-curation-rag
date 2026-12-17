"""Explicit registration of independently selectable collections."""

from .collectors.bean_brothers import shop
from .collectors.unspecialty import all_beans, wolpick

SOURCES = {
    "unspecialty/wolpick": wolpick.SOURCE,
    "unspecialty/all-beans": all_beans.SOURCE,
    "bean-brothers/shop": shop.SOURCE,
}
