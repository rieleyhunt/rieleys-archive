# Rieley's Archive

A static website for archived floppy disks. It shows every disk with a photo, a DIR printout and a file list, lets visitors search by disk name, file name or text on the disk, filters by machine, and boots any Kaypro II or Kaypro 4 disk in a virtual Kaypro right in the browser.

## What's in this folder

| File | What it does |
|---|---|
| `index.html` | The whole site, emulator included |
| `build_catalog.py` | Reads the disks folder and writes `disks/catalog.json` |
| `disks/` | Your disk images, photos, flux reads and descriptions |
| `.nojekyll` | Tells GitHub Pages to serve the files as they are |

## Adding a disk

Give every file for one disk the same name:

| File | Needed? |
|---|---|
| `xmas86.img` | Yes, the sector image |
| `xmas86.jpg` | Optional photo (.jpg, .png or .webp) |
| `xmas86.scp` | Optional raw flux read, shown as a download |
| `xmas86.txt` | Optional one line description for the table |

Then run `python build_catalog.py`. It lists every disk it added and skips any image without a readable directory, such as a double sided disk read on one side. Commit the disks folder with the new `catalog.json`.

## Commercial disks: the private folder

Put a disk's .img and .scp in `private/` instead of `disks/` and the site still lists it, with its photo, DIR printout, files and search, but shows "Listing only" instead of Boot and Download. The `.gitignore` keeps `private/` out of the repository, so those images never go online. Airport and xmas86 start out there; move a disk into `disks/` and rerun the script if you decide to share it.

## Putting it on GitHub Pages

1. Make a new public repository on GitHub, for example `archive`.
2. Upload everything in this folder, keeping the `disks` folder.
3. In the repository, open Settings, then Pages. Under Build and deployment pick "Deploy from a branch", choose your main branch and the root folder, and save.
4. After a minute the site is live at `https://<your username>.github.io/archive/`.

To use your own address later, such as `archive.gamegenies.ca`, add it under Settings, Pages, Custom domain, and point a CNAME record at `<your username>.github.io`.

## Limits worth knowing

GitHub refuses single files over 100 MB and suggests keeping a repository under about 1 GB. Kaypro images are 200K or 400K and a flux read is a few MB, so hundreds of disks fit.

## Testing on your own computer

Opening `index.html` straight from disk blocks loading the catalog. From this folder, run `python -m http.server` and open `http://localhost:8000`.
