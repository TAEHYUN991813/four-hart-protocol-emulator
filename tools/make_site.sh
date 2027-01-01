#!/bin/bash
# Pages 사이트를 만드는 스크립트: 첫 화면은 docs/site 의 소개 페이지, 3D 배치 보기는 layout.html, 브라우저 시연은 demo/
# usage: tools/make_site.sh <tt_submission folder> <site folder (may already hold the gds_render picture)>
set -eu
sub=$1; site=$2; root=$(cd "$(dirname "$0")/.." && pwd)
pdk=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["PDK"])' "$sub/pdk.json")
mkdir -p "$site/demo" "$site/assets"
cp "$sub"/*.gds "$site/tinytapeout.gds"
cp "$sub"/*.oas "$site/tinytapeout.oas"
cp "$root/docs/demo/index.html" "$root/docs/demo/program.html" "$root/docs/demo/draw.html" "$root/docs/demo/protocols.html" "$root/docs/demo/gates.html" "$root/docs/demo/by_ear.html" "$root/docs/demo/search.gif" "$site/demo/"
cp "$root/docs/site/index.html" "$site/"
cp "$root"/docs/site/assets/* "$site/assets/"
cat > "$site/layout.html" <<HTML
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Layout in the 3D viewer</title></head>
<body>
<p>Opening the layout in the 3D viewer of Tiny Tapeout. <a id="viewer" href="https://gds-viewer.tinytapeout.com/">Open it here</a> if nothing happens.</p>
<script>
const viewer = "https://gds-viewer.tinytapeout.com/?pdk=$pdk&model=" + encodeURIComponent(new URL("tinytapeout.oas", location.href).href);
document.getElementById("viewer").href = viewer;
location.href = viewer;
</script>
</body>
</html>
HTML
ls -la "$site" "$site/demo" "$site/assets"
