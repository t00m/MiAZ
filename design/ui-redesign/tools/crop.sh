# Run inside miaz-ux with tools/ at /work and design/ui-redesign/baseline-img at /dst.
set -e
cd /work/out
c(){ convert "$1" -crop "$2" +repage -strip -define png:compression-level=9 "/dst/$3"; }
c normal/10-main-wide.png 1280x860+0+0 01-main-default.png
c normal/10-main-very-narrow.png 560x860+0+0 02-main-550px.png
c normal/10-main-narrow.png 800x860+0+0 03-main-790px.png
c normal/30-review-mode.png 1280x860+0+0 04-review-mode.png
c normal/31-empty-search.png 1280x860+0+0 05-empty-state.png
c normal/41-three-selected.png 1280x860+0+0 06-selection-toolbar.png
c normal/50-rename-dialog.png 1024x700+0+0 07-rename-dialog.png
c pass2/74-massrename-date.png 1280x860+0+0 08-massrename-date.png
c normal/61-repo-settings.png 1024x730+0+0 09-repo-settings.png
c pass2/62-repositories.png 1280x860+0+0 10-repository-management.png
c normal/60-app-settings.png 1280x860+0+0 11-app-settings.png
c pass2/80-notes-page.png 1280x860+0+0 12-notes-page.png
c firstrun/01-firstrun.png 960x720+0+0 13-firstrun-welcome.png
c firstrun/03-firstrun.png 960x720+0+0 14-firstrun-create.png
c firstrun/05-firstrun.png 960x720+0+0 15-firstrun-summary.png
c firstrun/06-firstrun.png 1024x730+0+0 16-firstrun-after-finish.png
c pass2/70-add-menu.png 1280x860+0+0 17-add-menu.png
