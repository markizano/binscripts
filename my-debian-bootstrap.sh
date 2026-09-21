#!/bin/bash -x
# Usage:
# ROOTFS=/media/newos init.rc.sh

. /usr/local/bin/common.sh

[ "$UID" -eq 0 ] || { log_error_msg "Need to be invited to the party, dood..." >&2 && exit 1; }

# Override some environment variables that are unfortunately copied into the environment.
export HOME=/root
export HISTFILE=/root/.bash_history
export DISPLAY=$DISPLAY
export XAUTHORITY=/root/.Xauthority

chr="chroot $ROOTFS"
aptget='apt-get -oDPkg::Options::=--force-confold -oDPkg::Options::=--force-confdef'

MIRROR=${MIRROR:-http://deb.devuan.org/merged/}
DISTRO=${DISTRO:-excalibur}
BOOTSTRAP_TGZ=${BOOTSTRAP_TGZ:-"/media/tank/software/linux/debootstrap-devuan-$DISTRO.tgz"}

# Pipeline to replace this text if it gets out of order or too long of a line:
# echo $(echo ${INIT_PKGS} | perl -pe 's/,/\n/g' | sort | grep -vP $whitespace) | fold -w90 -s | while read line; do test -z "$first" && { eq='='; first=1; } || { eq='+='; }; echo "INIT_PKGS${eq}',${line}'"; done | perl -pe 's/ /,/g' | clip
INIT_PKGS='apt-transport-https,bash-completion,ca-certificates,command-not-found,coreutils,cryptsetup'
INIT_PKGS+=',curl,dirmngr,file,gpg,gpg-agent,ifupdown,locales,lsof,lvm2,pinentry-curses,plocate,nano'
INIT_PKGS+=',ncdu,openssl,python3,sudo,syslog-ng,tar,tree,wget'

PKGS=''

# Post-Install desired packages.
PKGS+='compton debootstrap fluxbox ftp git gnupg2 gparted ipcalc iw lm-sensors'
PKGS+=' nfs-common openssh-client openssh-server pciutils perl pkg-config pluma mousepad'
PKGS+=' python3-pip python3-setuptools rdate rsync screen sudo telnet terminator time'
PKGS+=' unzip whois wipe wireless-tools x11-xserver-utils xfsdump xfsprogs zip'

# Remote filesystems and Drivers
PKGS=' sshfs'

# libmesa for compiling kawpowminer
#PKGS+=' mesa-common-dev'

# Shells and tools
PKGS+=' terminator evince'
#PKGS+=' putty-tools'
PKGS+=' adb'
#PKGS+=' rdesktop'
PKGS+=' rar unrar'

# Databases
PKGS+=' mongodb-mongosh docker-ce'

# Chat and Mail
PKGS+=' hexchat transmission-cli transmission-gtk'

# Media
PKGS+=' mpv vlc slim console-setup'

# Favorites / Window manager / games
PKGS+=' google-chrome-stable'

PKGS+=' linux-image-6.6.58 linux-headers-6.6.58 linux-libc-dev=6.6.58-3'

#@TODO: I want to get around this by checking mount paths and attempting to mount if necessary.
log_warn_msg "I assume you have already partitioned your drives and mounted the root and boot filesystems."

test -z "$ROOTFS" && read -p 'What is the root of the filesystem I would be acting against? ' ROOTFS
test -d "$ROOTFS" || {
  #@TODO: Like above: Attempt to create the workspace and mount it.
  log_fail_msg "$ROOTFS does not appear to be a directory." >&2
  exit 1
}

# If we are just generating the tarball, exit early to avoid trying to install the rest of the system since
# debootstrap will wipe the directory clean afterwards.
function onlyMakeTarball () {
  bootstrap_dir="`dirname $BOOTSTRAP_TGZ`"
  test -d "$bootstrap_dir" || mkdir -p "$bootstrap_dir"
  debootstrap --make-tarball $BOOTSTRAP_TGZ --arch=amd64 --include=$INIT_PKGS --exclude=rsyslog --components="main" "$DISTRO" "$ROOTFS" "$MIRROR"
}
test -z "$ONLY_MAKE_TARBALL" || {
  onlyMakeTarball
  exit $?
}

function set_the_foundation () {
  log_info_msg "Now initializing the system... This make take some time."
  test -r "$BOOTSTRAP_TGZ" && bstrap="--unpack-tarball $BOOTSTRAP_TGZ"
  debootstrap $bstrap --arch=amd64 --include=$INIT_PKGS --exclude=rsyslog --components="main" "$DISTRO" "$ROOTFS" "$MIRROR"

  # Prevent the system from renaming eth0 to something stupid like enx9c69d3928fe1:
  ln -s /dev/null $ROOTFS/etc/udev/rules.d/80-net-setup-link.rules

  log_ok_msg "Done installing base system."
}

function set_locales () {
  log_info_msg "Let me fix locales right quick..."
  perl -i -pe 's/^#\s*(en_US.UTF-8.*).*/\1/' $ROOTFS/etc/locale.gen
  $chr locale-gen
  log_ok_msg "Locales fixed!"
}

function setup_gpg_keys () {
  log_info_msg "Acquiring keys for apt installs..."
  APT_KEYS='11EE8C00B693A745' # Opera
  APT_KEYS+=' EB3E94ADBE1229CF' # MS VSCode
  APT_KEYS+=' 7EA0A9C3F273FCD8' # Docker
  APT_KEYS+=' D980A17457F6FB06' # Signal-Desktop
  APT_KEYS+=' 7373B12CE03BEB4B' # Runescape
  APT_KEYS+=' C6ABDCF64DB9A0B2' # Slack
  APT_KEYS+=' 41DE058A4E7DCA05' # MongoDB
  APT_KEYS+=' 7721F63BD38B4796' # Google-Chrome
  $chr gpg --keyserver keyserver.ubuntu.com --recv-keys $APT_KEYS
  for key in $APT_KEYS; do
    $chr gpg -a --export $key > $ROOTFS/etc/apt/trusted.gpg.d/$key.asc
  done
  rm -r $ROOTFS/root/.gnupg
  $chr curl -vso /etc/apt/trusted.gpg.d/markizano.net.asc https://apt.markizano.net/key.asc
  $chr apt update
}

function add_i386_architecture () {
  $chr dpkg --print-foreign-architectures | grep -q i386 || $chr dpkg --add-architecture i386
  log_info_msg "Good. Now let's get those repositories up to date."
}

function add_foreign_packages () {
  log_info_msg "Setting up foreign package sites..."
  echo "deb [arch=amd64] https://download.docker.com/linux/debian trixie stable"              > $ROOTFS/etc/apt/sources.list.d/docker.list
  echo "deb [arch=amd64] http://dl.google.com/linux/chrome/deb/ stable main"                  > $ROOTFS/etc/apt/sources.list.d/google-chrome.list
  echo "deb [arch=amd64] http://repo.mongodb.org/apt/debian bookworm/mongodb-org/8.0 main"    > $ROOTFS/etc/apt/sources.list.d/mongodb.list
  echo "deb [arch=amd64] https://deb.opera.com/opera-stable/ stable non-free"                 > $ROOTFS/etc/apt/sources.list.d/opera-stable.list
  echo "deb [arch=amd64] https://apt.markizano.net kernel main"                               > $ROOTFS/etc/apt/sources.list.d/kernel.list

  echo "deb [arch=amd64,i386] $MIRROR $DISTRO main contrib non-free non-free-firmware" > $ROOTFS/etc/apt/sources.list
  echo "deb [arch=amd64,i386] $MIRROR $DISTRO-security main contrib non-free" >> $ROOTFS/etc/apt/sources.list
  echo "deb [arch=amd64,i386] $MIRROR $DISTRO-updates main contrib non-free" >> $ROOTFS/etc/apt/sources.list
  log_info_msg 'Foreign packages set!'
}

function mount_filesystems () {
  log_info_msg "Mounting filesystems..."
  (
    cd $ROOTFS
    mount -t proc proc proc
    mount -t sysfs sysfs sys
    mount -t devtmpfs -orw,nosuid,relatime,size=8142492k,nr_inodes=2035623,mode=755 udev dev
    mount --rbind /dev/pts dev/pts
  )
}

function install_pkgs () {
  log_info_msg "Now installing. This may take a while, depending on your network connection, core count, and IOPS available to disk..."
  # prevent wireshark from asking about non-root users being able to pkt-capture.
  #echo "wireshark-common wireshark-common/group-is-user-group error" | $chr debconf-set-selections
  echo "keyboard-configuration keyboard-configuration/layoutcode string us" | $chr debconf-set-selections
  $chr env DEBIANFRONTEND=noninteractive $aptget install -y $PKGS
  mkdir -m0700 $ROOTFS/root/.ssh
}

function install_bootloader () {
  test -n "$bootloader" || read -p 'Grub or rEFInd? [grub/refind] ' bootloader
  echo "$bootloader" | grep -iP '^g(?:rub)?$' && {
    $chr $aptget install -y grub2 || true
  }
  echo "$bootloader" | grep -iP '^r(?:efind)?$' && {
    # Need to install rEFInd separate since it may fail.
    $chr $aptget install -y refind || true
  }
}

function setup_perl () {
  # Perl
  yes | $chr cpan CPAN Net::Graphite File::Tail

}

function setup_system76_keyboard () {
  # Install the DKMS module needed to control the keyboard on System76
  # Without this, it just stays lit at blue instead of controlling the colors or being able to turn it off.
  # Only necessary on system76 laptop.
  (
    mkdir /tmp/system76-dkms
    mount -orw,size=1G /tmp/system76-dkms
    cd /tmp/system76-dkms
    git clone --branch=${SYSTEM76_DKMS_VERSION:-'1.0.22'} --depth=1 git@github.com:pop-os/system76-dkms.git
    make
    install -m644 src/system76.ko "$ROOTFS/lib/modules/$($chr uname -r)/kernel/drivers/platform/x86/"
  )
  umount /tmp/system76-dkms
  rmdir /tmp/system76-dkms
}

function install_markizano () {
  $chr addgroup --system --gid=200 apps
  $chr addgroup --gid=1006 kizano
  $chr adduser --gid=1006 --uid=1000 --home=/home/markizano --shell=/bin/bash markizano
  for group in apps docker staff wheel disk sudo floppy cdrom audio video plugdev netdev; do
    $chr adduser markizano $group || true;
  done

  rcscripts=$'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
Wg=='

  echo "$rcscripts" | base64 -d | $chr sudo -H -umarkizano -gkizano tar -C /home/markizano -Jxvf-
  gcc -o "$ROOTFS/home/markizano/bin/loadavg" "$ROOTFS/home/markizano/bin/loadavg.c"
  log_info_msg "Markizano installed!"
}

set -e

set_the_foundation
set_locales
setup_gpg_keys

log_info_msg "Ok! Let's see about those pretext packages."

add_i386_architecture
add_foreign_packages

log_info_msg "Excellent. Time for one more update."
$chr apt -q update

mount_filesystems
install_pkgs
install_bootloader
setup_perl
setup_system76_keyboard
install_markizano

log_ok_msg Complete.

