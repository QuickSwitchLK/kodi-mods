# Changelog

## VNC Server 1.0.4 – 1 Jan 2027

- **Kodi No Longer Freezes After Stopping a Video:** every screen grab asked the graphics driver for Kodi's current picture buffer, which hands back a new reference each time, and kmsvnc never gave those back (it also looked buffers up by that ever-new number, so it re-mapped the 4K buffer on every frame). Thousands of references built up on Kodi's screen and video buffers during long plays, and Kodi hung when a video stopped and it freed them (seen twice on 1 Jan after stopping UFC 335; JetKVM and the remote couldn't move it either).
- **Now:** every reference is handed back straight away, buffers are recognised by the buffer itself so each is mapped once, and a buffer Kodi hasn't shown for 2 seconds is let go. Grabbing the screen is lighter too. Tests check the number of held buffers stays at a handful over hours of simulated playback with videos starting and stopping.

## VNC Server 1.0.3 – 1 Jan 2027

- **Same Settings in Every Profile:** Kodi keeps a separate copy of an add-on's settings for each profile, so another profile (like a family profile) made its own VNC password and had its own frame rate. Now the main profile's settings are the ones used whichever profile is open, and a change made in any profile is saved for all of them.
- **Frames per Second Always Shows:** it was an Advanced setting, hidden when a profile's settings level is Standard.

## VNC Server 1.0.2 – 1 Jan 2027

- **The Whole Keyboard Works:** the arrows, Home, End, Page Up and Down, Insert, Delete, right Ctrl and Alt were ignored (kmsvnc only registered keys up to F12, so Linux dropped the rest; Tab and letters worked). One key table now drives both, with tests. Also added Shift+Tab, Pause, the Menu key, keypad arrows and media keys (Play/Pause, Stop, Next, Previous, Volume, Mute).
- **Held Keys and Disconnects:** holding an arrow repeats it, like a real keyboard. Keys or mouse buttons still held when a VNC app disconnects are let go, so nothing gets stuck.
- **New Picture Settings:** *Picture Size* (Full Size, Up to 1080p, Up to 720p; Kodi and the TV keep their own resolution, only the picture sent is smaller) and *Picture Quality* (Let the VNC App Decide, Low, Medium, High, for apps that use JPEG). New defaults: Up to 1080p and Medium.
- **Quicker to Respond:** a key press or click takes a new picture straight away. *Frames per Second* now start at 20 (an existing setting keeps its value).

## VNC Server 1.0.1 – 1 Jan 2027

- **Works at 4K.** kmsvnc keeps track of which parts of the screen changed in 64-pixel squares and only allowed 512 of them, so on KODI-Server's 4K screen (2040 squares) it stopped a second after starting with `Too many tiles (60x34), max 512`. It now allows 8192, enough for 8K.

## Install Page – 1 Jan 2027

- **Install straight from GitHub:** add `https://quickswitchlk.github.io/kodi-mods/install/` as a source in Kodi's File Manager and install the repository zip from there. No download or copying. `build.py` keeps `install/` pointing at the newest repository zip. Needs GitHub Pages switched on for this repository (main branch, root).

## VNC Server 1.0.0 – 1 Jan 2027

- **New add-on: Kodi's screen in any VNC app** (Termix, RealVNC Viewer and the like), on port 5900. It's Eugeniusz-Gienek's VNC Server (kmsvnc) with one change: kmsvnc now reads Intel's **Y-tiled** pictures, which KODI-Server's EliteDesk uses. Before, it stopped with `GET_FB failed`.
- **Needs `INTEL_DEBUG=noccs`** in `/storage/.config/kodi.conf` on Intel boxes that compress their picture (it shows as `CCS`). The TV picture doesn't change.
- **x86_64 boxes only for now.** Uninstall the Gienek one first so they don't both use port 5900.
- Frames per second start at 10, since putting a 4K picture back together costs some CPU.

## Harmony Helper 2.4.0 – 31 Dec 2026

- **For any room.** Choose This Room's Harmony, at the top of its settings, finds the Harmony Hubs in Home Assistant, shows what each one is doing now, and asks which activities use this box. No more typing entity names.
- **It still does nothing until it's set up on that box.** A box that's already set up carries on as it was, with the same status sensor.
- **Each room gets its own status sensor**, named after its hub. Before, every box used the same one unless it was changed by hand. It also says if another box already follows the hub you pick.
- **After choosing a hub**, auto shutdown waits until that Harmony has been on an activity that uses this box once, so a wrong choice doesn't switch the box off straight away.
- **Bluetooth is kept connected with Auto Shutdown switched off too.** Before, switching that off stopped both.

## New Box Starter 1.0.1 – 31 Dec 2026

- **Harmony Helper goes on every new box**, switched off, so there's no question about it any more. New Box Pack 1.0.1 brings it.

## Kodi Mods 1.22.0 – 31 Dec 2026

- **Kids Collections also shows a collection when every movie in it is rated G or PG**, whatever its genre. Before, only movies tagged Family counted. One movie with a higher rating, or no rating, still keeps a collection like that out.
- **It keeps itself up to date:** Kodi Mods works the list out again when Kodi starts and after the library is updated or cleaned. The rows already on Family Hub change by themselves, so there's no button to press.
- In a collection that shows, every G or PG movie shows now, not only the ones tagged Family. Movies with a higher rating stay hidden.

## Kodi Mods 1.21.2 – 31 Dec 2026

- **Set Up a New Box signs in to the NAS itself.** Kodi's folder picker for add-ons only offers places it already knows, and a fresh box has none, so there was nothing to pick. It now asks for the NAS's name, a user name and a password, tries them, and shows the folders there. The sign-in goes where Kodi keeps its own, and nowhere else.
- **Restart Kodi**, when the sign-in is right but the NAS still says no: it sets the Windows sharing versions to 2 and 3 if they're in the way, forgets an old sign-in for that NAS, restarts, and carries on from the sign-in.
- **Add-ons this box can't get are left out**, with the reason: the download is gone, or no repository on the box has it. The last message names them again, and so does the log.
- **The last message** also says to open each profile once. Kodi shows Never Logged On for new profiles until then.
- **Private Passwords**, a new switch under Fixes: Arctic Fuse 2 shows search suggestions above Kodi's keyboard, and sent whatever was typed to Google to get them, passwords included. Passwords are now left out. Suggestions still work for everything else.

## New Box Starter 1.0.0 – 31 Dec 2026

- **New Box Starter**, a new add-on for a fresh box with Kodi 22. It installs Arctic Fuse 2 and everything it uses with one question, switches to the skin and opens Set Up a New Box.
- **Why it isn't a plain pack:** Kodi looks for a required add-on in its own repository, or in the one the pack came from, and nowhere else. So the starter puts on a small New Box Repository, which points at these add-ons, the skin, and jurialmunkey's own address for what the skin uses. The pack is listed only there, in `newbox/`.
- **Arctic Fuse 2:** its author no longer offers it to Kodi 22, so an unchanged copy of version 2.12.12 is on this repository's [arctic-fuse-2](https://github.com/QuickSwitchLK/kodi-mods/tree/arctic-fuse-2) branch, under its own licence.
- **If something can't be downloaded** it says which add-on, and carries on from there when it's opened again.
- **Keep This Skin** is answered for you. The skin's first start covers that question, and Kodi goes back to its own skin after ten seconds without an answer.

## Kodi Mods 1.21.1 – 31 Dec 2026

- **Permission Denied after a start:** if the shared folder's address in Profile Sync had a login written inside it, Kodi used that login for the whole NAS, right or wrong, until the next profile switch. The login is now taken off the address, and Kodi's own saved sign-ins open the folder. The log says yes or no to whether there was one.
- **Ask When There's a New Setup is gone.** Nothing opens the shared folder at an ordinary start any more. Press Get Setup or Check when you want them.
- **Check Against the Master** tries every sign-in saved in the profile first, and names the folders that are refused.
- After a new setup, it no longer says everything matches when the shared folder couldn't be opened to look.
- **Get Setup** adds the Master's saved sign-ins to the ones on this box. It used to replace them, so one that only this box had was lost.
- **Trailers:** a trailer the NAS was too slow to find is looked for again after a minute, not only after a restart.
- **Pop-up messages:** a long one scrolls. It comes with Small Please Wait Box.

## Kodi Mods 1.21.0, UFC Events 1.0.2 – 31 Dec 2026

- **Fast Profile Switching:** Kodi stops the add-ons one at a time when a profile switches, and keeps the screen locked while it waits. An add-on that was asking about the screen couldn't stop, so Kodi waited the full five seconds for each one. Kodi Mods now makes it let go of the screen for a moment. It helps every add-on, not only ours, and comes with Say When Profiles Are Loading.
- **Skin Mouse Fix**, a new switch under Fixes: after the mouse had passed over Information on the Settings page, nothing was selected and no arrow worked until the skin was loaded again.
- **YouTube Loading Box:** a home row made from a YouTube search brought up a Loading Directory box each time it loaded. Those rows now ask YouTube to leave it out.
- **Not Installed Label:** an add-on opened from a repository said Not Installed even when it was. It now says Installed, or shows its date.

## Kodi Mods 1.20.1 – 31 Dec 2026

- **Screen staying dark after the Dim screensaver:** if the skin loads again while the screen is dimmed, Kodi can't fade the dark layer away any more, until it's restarted. An update to this add-on during the night did that. It now waits until the screen is awake. A box that's stuck now needs one restart of Kodi.

## Kodi Mods 1.20.0 – 31 Dec 2026

- **Check Against the Master**, a new button in Profile Sync: compares this box with the shared setup, profile by profile, and lists anything that's different or missing. It changes nothing.
- **Get Setup** compares first. Each line says The Same Here or which profile doesn't match, and anything that doesn't match is ticked, even if it was left off last time. After Kodi starts again it checks once more, and says so if anything didn't take.
- **Also copied now:** the view and sort order chosen in each folder (LibreELEC and CoreELEC), your own library lists, the Windows sharing and NFS versions, the weather location, the skin's font and theme, and crossfade.
- Add-on folders with "log" or "temp" somewhere in their name, such as "catalogs", were left out by mistake.
- A setup keeps a list of its own files. A box that can only see part of it now says so, and changes nothing.
- An add-on can cover the 1106 page with a picture while its rows change.

## Kodi Mods 1.19.0 – 30 Dec 2026

- **Get Setup, Go Back to a Backup and Set Up a New Box** now put everything in while Kodi is closed, on LibreELEC and CoreELEC. Kodi keeps its settings, sign-ins and menus in memory, and could write its own copy back over a new file. Now everything is copied to the box and checked first, Kodi closes, it all goes in, and Kodi starts again.
- If anything goes wrong part way, every file goes back as it was, Kodi still starts, and a message says so. On other systems it works as before.
- **Profile locks** (what each profile may open) and the **settings level** (Basic to Expert) travel with Kodi Settings. A PIN never does, and one that's already on a box stays.
- **Backups of a box** now hold its own sound, screen, refresh rate and other settings, to go back to on that box. They're never shared, and passwords are left out.
- Get Setup says which add-ons your rows need that this box doesn't have.
- An add-on that isn't installed says **Not Installed**, where Kodi gave the date 1601.

## Kodi Mods 1.18.0 – 30 Dec 2026

- **Trailer button in Information:** if a movie is still playing, it's left alone and a message says to stop it first.
- A movie you've just stopped keeps its own trailer quiet until you move off it and come back. On another movie, the wait starts a few seconds after the stop, because some TVs go black while they change back.
- **Profile Sync** copies the choices inside the mods as well: the trailer wait, fade, sizes, edges and position, and the preview picture size. Before, only the switches and Posters Across travelled.
- The tick list says when the setup was shared, and Kodi Mods warns you when it was shared by an older version.
- **Sources and Passwords** ticks itself whenever a profile's saved NAS sign-ins aren't the same as the Master's, and says which profile. Before, it only did when a profile had none, so a wrong or missing one stayed wrong. File Sources come across with it.
- **Add-on settings:** OK on a page's name on the left now goes into the page. It used to ask about resetting every setting on it. That's now **Reset This Page**, in Options.
- The small progress box stays on its side while the menus are built.
- "Loading directory" boxes are hidden. Other progress boxes are hidden while the skin starts, a profile opens or the menus are built.
- Names: **Skipping Mod** is now **Trickplay Mod**, **Show the Logo** is **Show the Clear Logo with Extra Details**, and the box says **Generating Skin Content**.

## Kodi Mods 1.17.0 – 30 Dec 2026

- **Trailers fade in and out.** The fan art or poster goes dark first, then the trailer comes up out of the dark. At the end the last picture stays for a second and fades away before the trailer stops. Moving off it is a quick fade. New setting: **Fade Speed** (Quick, Soft or Slow).
- Going up to the menu or to another row now counts as leaving the movie, so its trailer plays again when you come back.
- Coming out of Information onto the same movie always stays quiet.
- Kodi's busy circle is hidden while a trailer starts. It still shows for everything else.
- **New settings tabs:** Arctic Fuse 2 Mods, Trailer Mod, Skipping Mod, Weather Mod, Folder Mods and Profile Sync (was My Setup). The names are shorter, and every setting and button has help at the bottom of the window. Everything you've chosen stays as it was.
- **Check Now** is called **Check and Repair the Skin**.

## Kodi Mods 1.16.0 – 30 Dec 2026

- **New:** **Our Own Trailers**. Rest on a movie on the home rows and its trailer plays at the top right in place of the fan art, with soft edges. In Information it plays in the poster's place: go right past the last button to reach it, OK makes it large, OK again fills the screen, and OK once more goes back to normal. The Trailer button makes it large too.
- Only for movies in the library, and only a trailer file next to the movie. It never starts one from YouTube. It plays once, and nothing else starts after Stop.
- Settings for the wait (1 to 30 seconds), the size and edges on the home rows, and the size and height in Information. They work straight away.
- While it's on, the skin's own Play Trailers Automatically never starts, whatever its settings say.
- Rows that show a playlist in random order now have Random as their own sort as well. Without it, Kodi mixes them up again each time a video starts or stops. A copy of the menu from before is kept.
- **Fixed:** the Trickplay Preview leaned behind when skipping forward. Kodi doesn't land exactly on the time it shows, so the preview now works out where it will land (.mkv files). With a picture every 10 seconds it can still be about 5 seconds out.

## Kodi Mods 1.15.0 – 30 Dec 2026

- **New:** **Trickplay Preview While You Skip**. A small picture of the place you're skipping to, with its time, above the right end of the seek bar. It uses the Trickplay pictures Jellyfin saves next to a video, so movies, episodes and trailers all work. A video without them just has no preview. Pick Small, Medium or Large in the settings.
- Jellyfin makes a picture every 10 seconds unless told otherwise, so the preview can be a few seconds from where you land.

## Kodi Mods 1.14.2 – 30 Dec 2026

- The folder pictures shown as squares on the home screen have their names under them again. A long name scrolls when you're on it.

## Kodi Mods 1.14.1 – 30 Dec 2026

- **Sort My File Sources, outside the main profile:** My Arr Stack Downloads is never added whole. It asks which folders inside it to show, and makes one source from those. If the whole folder was already there, this replaces it.
- An entry for that folder that still opens an old address now follows the source.
- **Fixed:** a folder meant only for the main profile could be offered in another one, if that profile had a copy of the main one's menus.

## Kodi Mods 1.14.0 – 30 Dec 2026

- **New:** **Logo While You Skip**. Skipping through a video shows its logo at the bottom left, above the seek bar, with the details line under it. It shows the title when there's no logo. The skin had this as "Seekbar displays title details while seeking" up to version 2.2.8. It only shows while you skip, so pausing and the controls stay as they are.

## Kodi Mods 1.13.0 – 30 Dec 2026

- **New:** **Sort My File Sources**, in the settings under Arctic Fuse 2. It finds the folders next to your New and Clean ones that Kodi doesn't have yet, adds the ones you tick, and splits the home screen's File Sources row into four: NAS Sources, New File Sources, Clean File Sources and Library Sources. Everything already in the row is kept, and the old menu and sources are copied first. It works on the profile that's open.
- The folder pictures in those rows are squares with no text under them.

## Kodi Mods 1.12.2 – 30 Dec 2026

- **Favourites Fix** has its own switch in the settings, under Arctic Fuse 2. It stays on whether or not the Weather Screen is.

## Kodi Mods 1.12.1 – 30 Dec 2026

- **Weather Screen:** more space under the menu and at the bottom. The details are on three lines, with wind gusts added. 7 Days starts right under Hourly. The radar's title, time and progress marks are off the map. A long description scrolls.
- **Fixed:** with Up set to open Options, pressing Up on the search icon opened Options and then Favourites as well, which showed up when Options closed. It only opens Options now. This one comes with the Weather Screen, so it needs that switched on.

## Kodi Mods 1.12.0 – 30 Dec 2026

- **New:** the **Weather Screen**. When a home page heading only holds the Weather row, the weather fills the screen under the menu: what it's doing now, the rain radar moving on a darkened map, the next 10 hours and 7 days. Go down to pick a day, and press OK for the radar on its own. The Weather window looks the same.
- The background follows the weather, and the lines follow the colours picked in the skin.
- It needs the [OzWeather](https://github.com/bossanova808/weather.ozweather) add-on, version 3 or later for the hourly forecast. With any other weather add-on, or with **Weather Screen** switched off in the settings, the skin's own weather is left alone.

## Kodi Mods 1.11.0 – 30 Dec 2026

- **New:** **Add Kids Collections to Family Hub**, in the settings under Arctic Fuse 2. It adds two rows to a home page called Family Hub: collections of Family movies rated G or PG, and the movies in the one you're on. A movie with a higher rating, or no rating, is left out, and so is a collection with only one movie that fits.

## Kodi Mods 1.10.3 – 30 Dec 2026

- **Folder Pictures** lets another add-on put its own background on a page for a moment, while the page's rows are loading.

## Kodi Mods 1.10.2 – 30 Dec 2026

- **Fixed:** with a mouse, the large folder title and its picture went away when the pointer left a home screen row and nothing was selected. The last folder's stay up now.

## Kodi Mods 1.10.1 – 30 Dec 2026

- **Fixed:** a folder further down inside a menu row, such as a locked one, kept asking for its old picture after 1.10.0. Every level of a menu is checked now.

## Kodi Mods 1.10.0 – 29 Dec 2026

- **Folder Pictures** knows 12 more folder names: My New TV Series, My New Music, My New Radarr, Lidarr, Sportarr and JDownloader Downloads, My New Game ROMs, and My Clean TV Series, Music, Books, UFC and Entertainment.
- **The colour follows the program:** Radarr yellow, Sonarr light blue, Lidarr green, Sportarr white, Grimmory orange, JDownloader green and yellow.
- **New drawings** for My Movies, My Movies 4K, My New Movies, My Clean Movies, My New Entertainment and My UFC Collection. Boxes that have the old ones change over by themselves.
- A number in front of a folder's name, like "05 ] - My New TV Series", no longer stops it being recognised.
- A new source gets its picture as soon as it's added, so it shows after one restart. It used to take two.

## Kodi Mods 1.9.1 – 29 Dec 2026

- **My Setup** also brings the **Control** page (Settings, Services): the web server and remote control switches, the port, the username and the web interface.
- The web server's password never travels. If a box has no password yet, its web server switches are left as they were, and a message at the end says which profile needs one.
- Kodi may ask on screen before it lets other devices control the box. That's its own question, and nothing changes if you say no.
- HTTPS stays on each box, because it needs certificate files there.

## Kodi Mods 1.9.0 – 29 Dec 2026

- **My Setup brings Kodi's own settings**, for each profile: how lists look and sort, the library, files, language and region, subtitles, screensaver and a few more. A profile made by hand on another box used to be left on Kodi's defaults.
- It also brings favourites, news feeds, playlists, and the network locations that go with the sources.
- **What stays on each box:** sound, screen, video decoding, network, names, PINs and passwords for Kodi's own services, power, and scanning the library at startup. Whether files can be deleted stays as well.
- **Sources and Passwords** is ticked by itself when a profile on this box has no logins saved. Before, it was easy to miss, and that profile couldn't open the NAS.
- The Master has to share again before the others can get these.

## Kodi Mods 1.8.1 – 29 Dec 2026

- An add-on can ask for its settings to stay on the box. Sharing, backups and the list of add-ons for a new box all leave it out.

## Kodi Mods 1.8.0 – 29 Dec 2026

- **Folder Pictures** now copies its pictures into real folders by itself. Each time a profile with a source called **My Multimedia** opens, it looks for the folders it has pictures for (Movies, Pictures, Reality TV and Scenes) and copies in any that are missing.
- It replaces its own older pictures with newer ones. A picture somebody else put there is left alone, and nothing is ever deleted.
- If Kodi's login can only read there, it says so once and leaves the folder as it is.
- There's a switch for it in the settings: **Copy Pictures into the My Multimedia Folders**.

## Folder Pictures Script – 29 Dec 2026

- New: **[Get Folder Pictures](folder-pictures/README.md)**, a file for Windows. Put it in the folder that holds your folders and double-click it, and it copies in the newest pictures. The pictures are in this repository now.

## Kodi Mods 1.7.5 – 29 Dec 2026

- **Folder Pictures** have wide pictures for rows set to **Landscape**. Before, those rows only had the square to show.
- Real folders that hold their own pictures need one more file for this: `landscape.jpg`.

## Kodi Mods 1.7.4 – 29 Dec 2026

- **Folder Pictures** also work for real folders that hold their own pictures, both in a row on the home screen or a hub page and inside Files. The folder needs all five: `folder.jpg` (square), `fanart.jpg` (background), `fanart-soft.jpg` (soft glow), `banner.jpg` and `clearlogo.png` (title logo). Don't add a `poster.jpg`.
- **Known limit:** the skin can't check whether `clearlogo.png` is there. In a row, a folder that has `folder.jpg` but no `clearlogo.png` shows no large title. The name under its square still shows.

## Kodi Mods 1.7.3 – 29 Dec 2026

- **Menus no longer cross over between profiles.** Arctic Fuse 2's menu editor keeps the menu in memory when another profile opens. Changing a menu then saved the first profile's menu over the second's. It's now cleared every time a profile opens.
- **Go Back to a Backup** can bring back just the menus, and just one profile. On the Master, the setup it last shared is in the list too.
- **Folder Pictures:** the background and title logo stay on screen when you go back up to the home menu, instead of changing to plain text.

## Kodi Mods 1.7.2 – 29 Dec 2026

- Folder Pictures now work in rows of folders made by hand in the skin's menus. The background and title logo didn't show there, because the skin saves a picked picture's address in a form they can't be worked out from. That's tidied up at each start.
- Items in those rows that still have a plain Kodi icon get the square as well. Icons somebody chose are left alone.

## Kodi Mods 1.7.1 – 29 Dec 2026

- Folder Pictures are set as soon as the add-on is updated. Before, they waited for the home screen, so restarting from the add-ons screen needed a second restart.

## Kodi Mods 1.7.0 – 29 Dec 2026

- New: **Folder Pictures**. The list of sources in Files gets a neon square for each one, with its own background and title logo when you land on it. Works in every view, in every profile on the box.
- It goes by the source's name. A source it doesn't know, or one with a picture somebody chose, is left alone.
- Nothing is put in the shared folders. Kodi reads its list of sources when it starts, so it asks for one restart.
- Switching it off takes the pictures out again and puts the skin's own files back.

## Kodi Mods 1.6.0 – 29 Dec 2026

- New in **My Setup**: **Set Up a New Box**. From a fresh Kodi with Arctic Fuse 2 and this add-on, it asks for the folder and which box this is, installs the add-ons you tick, makes the Master's profiles, and puts on its menus, settings, logins, dates and Celsius.
- **Never copied:** PINs, Trakt sign-ins, sound, screen and Harmony Helper. The new profiles start with the sound and screen settings the new box already has.
- It stops before changing anything if the two boxes have different versions of Kodi, and asks if the skin is a different version.
- If the profiles aren't there after the restart, it offers to try again, or shows how to add them by hand.
- **Share My Setup** has to be pressed again on the Master first, because the button needs a few more details in there.

## Kodi Mods 1.5.2 – 29 Dec 2026

- **Small Please Wait Box** now says Generating Content, Please Wait. The big panel no longer flashes up for a moment as it closes.
- Fixed: the small box, and other add-ons' progress messages, blinked at every update.

## Harmony Helper 2.3.1 – 29 Dec 2026

- **The Status line could say Not Used on This Box while it was running.** Pressing Apply in the settings puts back the text from when the page was opened, and the add-on didn't notice. Now it checks what's really there. The switch itself was always saved.
- A change in the settings counts within a second or two, instead of at the next check.

## Harmony Helper 2.3.0 – 29 Dec 2026

- **Off until you switch it on:** Status, **Use Harmony Helper on This Box**. While it's off it does nothing and shows nothing. **After updating, switch it on once on the box that needs it.**
- **One set of settings for the whole box.** The Home Assistant address, token and everything else are typed in once, and every Kodi profile uses them. An empty profile picks them up from one that's already set up, or from the older version's settings.

## Kodi Mods 1.5.1 – 29 Dec 2026

- **My Setup** no longer offers Harmony Helper's settings from another box. They're still in each box's own backups.

## Kodi Mods 1.5.0 – 29 Dec 2026

- New: **Letters While You Skip**. When you skip through a library by letter, # and A to Z show where the skin's scroll bar goes: down the right in wall and list views, along the bottom in row views. The letter you're on is lit in your highlight colour, and nothing else on screen moves. It shows when the library is sorted by name, and has its own switch.

## Kodi Mods 1.4.0 – 29 Dec 2026

- **My Setup** also shares the Kodi Mods settings: Posters Across and the switch for each fix, as one line in the tick list. The folder, this box's name and the Master switch always stay with each box. The Master has to share again for the others to see it.

## Kodi Mods 1.3.0 – 29 Dec 2026

- New: **Small Please Wait Box**. The skin's "Generating content" message is a small box with a spinner in the top right corner, instead of a panel with a Cancel button sliding in. Every other message still uses the skin's own panel. It can be switched off in the settings.

## UFC Events 1.0.1 – 29 Dec 2026

- Inside an event, the parts run early prelims, prelims, main card. The event's own card still shows the main card's poster.

## Kodi Mods 1.2.2 – 29 Dec 2026

- **My Setup** progress keeps moving: a count of the files and settings going in, seconds while the skin builds its menus, then a count of the add-on settings. The box comes back after the skin reloads.
- The restart message says the setup is on and what the restart is for.
- When a profile can't open a network folder, it says each profile keeps its own sign-ins and which profile to try.
- A profile that uses another skin is told so at the start, before it's asked about a new setup.

## Kodi Mods 1.2.1 – 29 Dec 2026

- **My Setup** stopped with "Couldn't write to the folder" after a single failed write. It now tries each file up to five times and reads it back directly.
- If a backup still can't go in the folder, it asks whether to carry on with the full backup kept on the box. **Go Back to a Backup** lists that one as On This Box.
- Add-ons this box doesn't have show in the tick list as Not Installed Here. The LibreELEC and CoreELEC settings are never offered, because they belong to one box.
- Errors are written to the Kodi log with the reason.

## Kodi Mods 1.2.0 – 29 Dec 2026

- **My Setup** is built around one **Master** box. **Share My Setup** puts its setup in the folder; the other boxes ask at start whether to use a new one (Use It, Not Now or Skip It), or use **Get Setup from the Master**.
- A tick list of what to take: menus, Arctic Fuse settings, each add-on that's on that box, sources and passwords, and advanced settings. Anything set up differently on that box starts unticked, and the ticks are remembered.
- Every box has its own folder with dated backups (the last 10). **Back Up This Box** makes one any time, one is made before every change, and **Go Back to a Backup** lists them. The newest is on the box as well, for when the folder can't be reached.
- Two boxes can't both be the Master or use the same name.
- A setup saved by 1.1.0 becomes the first shared setup.
- The folder now holds real passwords if you share them, so keep it private. Never saved: PINs and Trakt sign-ins.

## Repository – 29 Dec 2026

- The last 3 earlier versions of each add-on stay in the repository, so the Versions button in Kodi can go back.

## Kodi Mods 1.1.0 – 29 Dec 2026

- **My Setup** (in the add-on's settings): choose a folder, on a NAS for example, then **Save My Setup** or **Put My Setup on This Box**. It covers every profile's Arctic Fuse 2 menus, rows, views, highlight colours and skin settings.
- Each profile has its own named folder, the last 5 saves are kept, and restoring asks first and keeps a copy of what was there.
- Never saved: PINs, Kodi's saved passwords and other add-ons' logins. A login inside an address in a menu file is taken out.
- The skin builds its menus again by itself after a restore.

## Kodi Mods 1.0.4 – 29 Dec 2026

- Family and Children's TV shows are separate playlists now, each with a new and a random one. 1.0.3 put them together.

## Kodi Mods 1.0.3 – 29 Dec 2026

- Four playlists for home screen rows: New Family TV Shows, Random Family TV Shows, New Family Movies and Random Family Movies. They look for the genres Family, Children and Kids by name. A row that opens a genre picked from the library uses its number, which can change when the library is rebuilt.

## Kodi Mods 1.0.2 – 29 Dec 2026

- The view is now called **Wall Poster with Text** (it was Wall Poster with Titles). A box already using it keeps using it.
- It can also show 7 across, with posters nearly as big as the skin's own Wall Poster view. 8 is still the default.
- It always shows exactly two rows and stops where the skin's own walls stop. At 8 and 9 across, a slice of a third row used to show at the bottom.
- The list of views shows a preview picture of it, matching the number across. It showed the plain Wall Poster picture before.

## UFC Events 1.0.0 – 29 Dec 2026

- First version: one folder per event, playlists for the movie rows without UFC, and a filter for a YouTube press conference row.

## Kodi Mods 1.0.1 – 28 Dec 2026

- First version (1.0.0 only had a differently written view name), for Arctic Fuse 2 version 2.12.12: Profile PIN Fix, Loading Messages and the Wall Poster with Titles view.

## Harmony Helper 2.2.0 – 28 Dec 2026

- First version in this repository. Copies the settings from an older version on the same box and switches that one off.
