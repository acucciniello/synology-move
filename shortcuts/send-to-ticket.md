# iPhone Shortcut: "Send to Ticket"

Share a clip from Photos, pick the Notion ticket, and it lands in that ticket's
`Raw Footage` folder on the NAS. Works anywhere your iPhone has Tailscale on.

## Before you build it
1. On the NAS (DSM > Control Panel > User): create a user `shortcut-upload` with
   read/write on the `Content` shared folder only, and File Station allowed.
2. Install Tailscale on the iPhone and sign in to the same tailnet as the NAS.
3. Note the NAS Tailscale name (e.g. `synology` or `synology.tailXXXX.ts.net`).
   Below it is written as `NAS`.

## Build it (Shortcuts app > + > rename to "Send to Ticket")
1. Tap the (i) > turn on **Show in Share Sheet**. Accept: Images, Media.
2. **Text**: `http://NAS:5000/webapi` > Set Variable `Base`.
3. **Get Contents of URL** (GET):
   `Base/auth.cgi?api=SYNO.API.Auth&version=6&method=login&account=shortcut-upload&passwd=YOUR_PASSWORD&session=FileStation&format=sid`
4. **Get Dictionary Value** `data.sid` > Set Variable `SID`.
5. **Get Contents of URL** (GET):
   `Base/entry.cgi?api=SYNO.FileStation.List&version=2&method=list&folder_path=/Content/Videos&sort_by=crtime&sort_direction=desc&limit=40&_sid=SID`
6. **Get Dictionary Value** `data.files` > **Repeat with Each** > Get Dictionary Value `name` > End Repeat.
7. **Choose from List** (prompt: "Which ticket?") > Set Variable `Ticket`.
8. **Repeat with Each** item in *Shortcut Input*:
   - **Get Contents of URL**, Method **POST**, Request Body **Form**, URL
     `Base/entry.cgi?api=SYNO.FileStation.Upload&version=2&method=upload&_sid=SID`
     Form fields, in this order (file must be last):
     - `path` = `/Content/Videos/Ticket/Raw Footage`
     - `create_parents` = `true`
     - `overwrite` = `false`
     - `file` (type File) = *Repeat Item*
9. **Show Notification**: "Sent to Ticket".

Tip: newest tickets show first because the list is sorted by creation date, and the NAS
creates a folder for every new Notion ticket within about 5 minutes.
