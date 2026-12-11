# Maintainer: Said <youremail@example.com>
pkgname=hel-markdown
pkgver=2.0.0
pkgrel=1
pkgdesc="Fast Markdown editor with live preview, math, diagrams and full Arabic/RTL support for Helwan Linux"
arch=('any')
url="https://github.com/helwan-linux/hel-markdown"
license=('MIT')
depends=('python' 'python-pyqt5' 'python-markdown' 'python-pygments')
optdepends=('python-pyqt5-webengine: full preview engine (MathJax math, Mermaid diagrams, best PDF export)')
source=("$pkgname::git+https://github.com/helwan-linux/hel-markdown.git")
md5sums=('SKIP')

package() {
    cd "$srcdir/$pkgname"
    local appdir="$pkgdir/usr/share/$pkgname"

    install -d "$appdir/icons"
    install -m644 *.py "$appdir/"
    install -m644 icons/halwanmark.png "$appdir/icons/"

    # launcher: the app lives in /usr/share, not in /usr/bin
    install -d "$pkgdir/usr/bin"
    printf '#!/bin/sh\nexec python3 /usr/share/hel-markdown/main.py "$@"\n' > "$pkgdir/usr/bin/hel-markdown"
    chmod 755 "$pkgdir/usr/bin/hel-markdown"

    install -Dm644 icons/halwanmark.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/hel-markdown.png"
    install -Dm644 halwanmark.desktop "$pkgdir/usr/share/applications/hel-markdown.desktop"
}
