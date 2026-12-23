#!/usr/bin/env python3
"""Точка входа: python main.py [путь к result.json] [опции].

Примеры:
    python main.py --demo
    python main.py result.json --all
    python main.py result.json --users "1,3,даша" --html --open
"""
import sys

from profanity_analyzer.cli import main

if __name__ == "__main__":
    sys.exit(main())
