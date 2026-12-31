#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
folder=$(kdialog --getexistingdirectory "$HOME" --title "Choose your working Wand Proton folder containing pfx") || exit 0
kdialog --yesno "Close Wand and all games first. This copies the selected profile, including its local login, to your private Wand Bridge data folder. Use your own dedicated Wand profile only. Continue?" || exit 0
if message=$(/usr/bin/python3 setup.py "$folder" 2>&1); then
    kdialog --msgbox "$message"
else
    kdialog --error "$message"
    exit 1
fi
