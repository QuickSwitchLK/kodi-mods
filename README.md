# Kodi Mods

Kodi add-ons, plus some small fixes and extras for the [Arctic Fuse 2](https://github.com/jurialmunkey/skin.arctic.fuse.2) skin. Install the repository once and Kodi keeps everything in it up to date.

## Install

Straight from GitHub, nothing to download:

1. In Kodi: **Settings › System › Add-ons** and switch on **Unknown Sources**.
2. **Settings › File Manager › Add Source**, enter `https://quickswitchlk.github.io/kodi-mods/install/` and name it **Kodi Mods**.
3. **Settings › Add-ons › Install from Zip File › Kodi Mods**, and pick the repository zip.
4. **Install from Repository › Kodi Mods Repository**, and install what you want.
5. For updates by themselves: **Settings › System › Add-ons › Updates › Install Updates Automatically**.

Or download **[repository.quickswitch.kodimods-1.0.0.zip](https://github.com/QuickSwitchLK/kodi-mods/raw/main/repo/repository.quickswitch.kodimods/repository.quickswitch.kodimods-1.0.0.zip)**, put it somewhere Kodi can see (don't unzip it) and use that in step 3. Either way, the repository keeps every add-on up to date from GitHub from then on.

## Setting Up a Fresh Box

For a new box with **Kodi 22** and nothing on it yet:

1. Set the sound and screen first.
2. **Settings › System › Add-ons:** switch on **Unknown Sources**, and set **Update Official Add-ons From** to **Any Repositories**.
3. Install the repository zip, as above.
4. **Install from Repository › Kodi Mods Repository › Program Add-ons › New Box Starter**, then open it.

It installs Arctic Fuse 2 and everything it uses, switches to it, and opens Set Up a New Box.

## What's in It

### New Box Starter

Installs the skin, what it uses and the add-ons below in one go. If one can't be downloaded it says which. Open it again to carry on from there. Leave the New Box Repository and New Box Pack installed: they keep those add-ons up to date and together. Harmony Helper is offered, not included.

### Kodi Mods

For **Arctic Fuse 2 version 2.12.12**. It checks the skin each time Kodi starts, and puts its files back if they've gone missing. Any other version of the skin is left alone.

| Mod | What It Does |
|---|---|
| Profile PIN Fix | The first profile switch after a start could open a locked profile without asking for its PIN. Now it always asks |
| Loading Messages | "Please Wait" on screen while Kodi switches and loads profiles |
| Small Please Wait Box | A small box with a spinner in the corner while the skin updates its menus, instead of the big panel with Cancel |
| Letters While You Skip | # and A to Z in place of the scroll bar while you skip by letter, with the letter you're on lit up |
| Folder Pictures | A neon square, background and title logo for each source in Files that has a name it knows |
| Weather Screen | The weather filling the home screen or the Weather window: now, a moving rain radar, the next 10 hours and 7 days. Needs the OzWeather add-on |
| Favourites Fix | Pressing Up on the search icon could open Options and then Favourites as well. Now it only opens Options |
| Private Passwords | The skin's search suggestions sent whatever was typed on Kodi's keyboard to Google, passwords too. Now passwords are left out |
| Logo While You Skip | The logo, or the title, at the bottom left above the seek bar while you skip through a video |
| Trickplay Preview While You Skip | A picture of the place you're skipping to, from the Trickplay pictures Jellyfin saves next to your videos |
| Our Own Trailers | A movie's own trailer file plays on the home rows, and in the poster's place in Information. It fades in and out. Never YouTube |
| Wall Poster with Text | A new view: smaller posters, 7, 8 or 9 across, with the title underneath. Long titles scroll when highlighted |

Each one has a switch in the add-on's settings, with help at the bottom of the window. The tabs are Arctic Fuse 2 Mods, Trailer Mod, Trickplay Mod, Weather Mod, Folder Mods and Profile Sync. Switching it off puts the skin's own files back, so do that **before** uninstalling the add-on.

Folder Pictures also works for real folders that hold their own pictures. It copies a set into the Movies, Pictures, Reality TV and Scenes folders inside a source called My Multimedia, and never replaces a picture you put there yourself. If Kodi can't write there, **[Get Folder Pictures](folder-pictures/README.md)** does it from a Windows PC with a double-click.

**Sort My File Sources** splits the home screen's File Sources row into NAS Sources, New File Sources, Clean File Sources and Library Sources. It also offers the folders next to your New and Clean ones that Kodi doesn't have yet. On the tick list, press Right until a small menu opens, then go up to **OK**.

**Profile Sync** (in the add-on's settings) shares one box's setup with your others through a folder, on a NAS for example:

1. On every box, choose the same folder and give the box a name.
2. On the box you make your changes on, switch on **This Is the Master** and press **Share My Setup**.
3. On the others, press **Get Setup from the Master** when you want it, and tick what to take: menus, skin settings, Kodi's own settings, favourites and playlists, Kodi Mods settings, add-ons, sources and passwords, advanced settings.

For a fresh box, install Arctic Fuse 2 and this add-on, set the sound and screen, then press **Set Up a New Box**. It installs the add-ons you tick, makes the profiles and puts the shared setup on. If the box has no network places yet, it asks for the NAS's name and your sign-in first. PINs, Trakt sign-ins, sound and screen are never copied.

Kodi's own settings come across for each profile, except the ones that belong to a box: sound, screen, video decoding, network, names, power and locks. The Control page (Settings, Services) comes too, without the web server's password.

Every box keeps its own dated backups in the folder, and **Go Back to a Backup** puts one back. Add-on settings, sources and advanced settings can hold real passwords, so keep the folder private. PINs and Trakt sign-ins are never saved. Profiles have to exist on the other box first, with the same names.

To use the new view: open Movies or TV Shows, press down to the row of buttons at the bottom, choose **View**, then **Wall Poster with Text**.

It also has New and Random playlists of Family movies, Family TV shows and Children's TV shows for home screen rows, in `special://home/addons/service.quickswitch.kodimods/resources/playlists/`. They look for the genre by name, so they keep working when the library is rebuilt.

### UFC Events

Turns the UFC movies in your Kodi library into one card per event, newest first, with the main card, prelims and early prelims inside. Parts are matched by release date and the name before the colon ("UFC 300: …").

For the Arctic Fuse 2 home screen, add a row with the path `plugin://plugin.video.quickswitch.ufcevents/` and a **Stacked Folder** row straight after it, which then shows the parts of the highlighted event.

It also has Unwatched, In Progress, Top Rated and Random Movies playlists with UFC left out, in `special://home/addons/plugin.video.quickswitch.ufcevents/resources/playlists/`.

### Harmony Helper

For a Kodi box used with a Logitech Harmony Hub and Home Assistant. Shuts the box down when the Harmony moves to something else, and keeps the hub's Bluetooth keyboard link connected. It can go on every box, and does nothing until you press **Choose This Room's Harmony** in its settings. That asks for your Home Assistant address and token, lists the Harmony Hubs it finds there, and asks which activities use the box. Each room has its own status sensor in Home Assistant. Auto shutdown can stay off: the Bluetooth link is kept connected either way. Every profile on the box uses the same ones, and they stay on your box.

### VNC Server

Kodi's screen in any VNC app (port 5900), with its mouse and keyboard. It's [Eugeniusz-Gienek's VNC Server (kmsvnc)](https://github.com/Eugeniusz-Gienek/kodi-addons) with kmsvnc taught to read Intel's Y-tiled pictures, so it works on newer Intel boxes too (see [`kmsvnc/`](kmsvnc)). If the picture is compressed, add `INTEL_DEBUG=noccs` to `/storage/.config/kodi.conf` and restart; the TV picture doesn't change. A password is made on the box at the first start and can be changed in its settings. *Picture Size* sends a smaller picture than the screen (Up to 1080p by default) and *Picture Quality* sets the JPEG quality, so it keeps up over VNC. x86_64 boxes only for now.

## Changing an Add-On

Edit it in `addons/` (or `pack/` for the list New Box Starter installs), raise its version in `addon.xml`, run `python3 build.py`, and commit the lot. `build.py` refuses to build if it finds anything that looks private, such as home network addresses or tokens.

## Licence and Credit

The add-on code is under the [MIT licence](LICENSE). The changed skin files in `addons/service.quickswitch.kodimods/resources/skins/` come from Arctic Fuse 2 by [jurialmunkey](https://github.com/jurialmunkey) and stay under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The [arctic-fuse-2](https://github.com/QuickSwitchLK/kodi-mods/tree/arctic-fuse-2) branch holds an unchanged copy of Arctic Fuse 2 version 2.12.12, also by jurialmunkey and under the same CC BY-NC-SA 4.0 licence. This is not an official part of the skin, so please don't report problems with it there. VNC Server's Kodi code is by Eugeniusz-Gienek under the [Apache 2.0 licence](addons/service.quickswitch.vnc/LICENSE.txt), and kmsvnc is by signal-slot and Eugeniusz-Gienek under the [MIT licence](addons/service.quickswitch.vnc/bin/LICENSE.kmsvnc); our changes to kmsvnc are in [`kmsvnc/intel-y-tiling.patch`](kmsvnc/intel-y-tiling.patch).
