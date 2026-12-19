# Rieley's Archive

A static website for archived floppy disks. It shows every disk with a photo, a DIR printout and a file list, lets visitors search by disk name, file name or text on the disk, filters by machine, and runs disks right in the browser on emulators for the machines they came from: a virtual Kaypro for CP/M disks and a DOS PC for PC disks so far.

## What's in this folder

| File | What it does |
|---|---|
| `index.html` | The whole site, emulator included |
| `build_catalog.py` | Reads the disks folder and writes `disks/catalog.json` |
| `dos/` | The DOS PC: DOSBox built for the web (GPL 2, see `dos/README.txt`) |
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

PC disks work the same way. Any 160K, 180K, 320K, 360K, 720K, 1.2M or 1.44M image is read as a DOS disk, so its files, folders and text are searchable, and it runs on the DOS PC with the disk in drive A. A PC disk with no DOS files on it (a booter) starts the PC from the disk instead.

Games that came on several disks go together as a set. Name the first disk plainly and the rest with a dash and a suffix, for example `Centurion.img`, `Centurion-Data-1.img` and `Centurion-Data-2.img`. Booting any of them loads the whole set: the DOS PC copies every disk into one folder on drive C, like installing to a hard disk, so the game never needs a disk swap.

A photo of the box goes in `disks/` as the first disk's name plus `-box`, for example `Centurion-box.jpg`, and shows on every disk page in the set.

Then run `python build_catalog.py`. It lists every disk it added and skips any image without a readable directory, such as a double sided disk read on one side. Commit the disks folder with the new `catalog.json`.

## Commercial disks: the private folder

Put a disk's .img and .scp in `private/` instead of `disks/` and the site still lists it, with its photo, DIR printout, files and search, but shows "Listing only" instead of Boot and Download. The `.gitignore` keeps `private/` out of the repository, so those images never go online. Airport and xmas86 start out there; move a disk into `disks/` and rerun the script if you decide to share it.

You can still play a private disk yourself. When the site runs on your own computer (see Testing below), private disks get a Boot here button that loads the image straight from `private/`. On the live site, the DOS PC's Load a disk image button runs any image from your computer without uploading it anywhere.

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
