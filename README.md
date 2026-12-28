# PROJECT BURST - plugin

The BepInEx plugin that lets the DMM client (version 8.4.0) run offline as the game's offline version 9.0, and the
scripts that build the English texts from a language pack.

**No game files here.** The plugin works on the player's own client.

This repository holds our own part of the module, one commit for each released version:

| Folder or file | What it is |
| --- | --- |
| `plugin/` | the plugin (compiled) |
| `builder/` | the scripts that build the English texts |
| `licences/`, `THIRD_PARTY_NOTICES.txt` | the licences of the software the complete module holds |
| `module.json` | the module's version and every file with its SHA-256 |

The complete module, with BepInEx, the .NET runtime and the loader (all unchanged), is the zip of each release.
`module.json` lists those files too, so `check_module.py` passes only on the unpacked zip.

## Licence

Our own code is under the MIT licence (`LICENSE.txt`); the third-party software keeps its own licences.
