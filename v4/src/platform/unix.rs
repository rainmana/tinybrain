use anyhow::{Context, Result, ensure};
use std::{
    ffi::CString,
    fs::{File, Metadata, OpenOptions},
    os::fd::AsRawFd,
    os::unix::{
        ffi::OsStrExt,
        fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
    },
    path::{Path, PathBuf},
};

pub(crate) type Stage = tempfile::TempDir;

pub(crate) fn stage(parent: &Path, prefix: &str) -> Result<Stage> {
    // Create the directory privately, even when the caller did not run
    // the CLI's startup code. Never rely on a later chmod or change umask
    // while other threads may be creating files.
    Ok(tempfile::Builder::new()
        .prefix(prefix)
        .permissions(std::fs::Permissions::from_mode(0o700))
        .tempdir_in(parent)?)
}

pub(crate) fn install_new(from: &Path, destination: &Path) -> Result<()> {
    let from = CString::new(from.as_os_str().as_bytes())?;
    let to = CString::new(destination.as_os_str().as_bytes())?;
    #[cfg(target_os = "linux")]
    let status = unsafe {
        libc::renameat2(
            libc::AT_FDCWD,
            from.as_ptr(),
            libc::AT_FDCWD,
            to.as_ptr(),
            libc::RENAME_NOREPLACE,
        )
    };
    #[cfg(target_os = "macos")]
    let status = unsafe { libc::renamex_np(from.as_ptr(), to.as_ptr(), libc::RENAME_EXCL) };
    if status == -1 {
        return Err(std::io::Error::last_os_error()).context("publishing new directory");
    }
    File::open(super::parent(destination))?
        .sync_all()
        .context("directory published but parent directory sync failed")
}

pub(crate) fn lock_engagement(path: &Path, writer: bool) -> Result<File> {
    let dir = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
        .open(path)?;
    let meta = dir.metadata()?;
    ensure!(
        meta.uid() == unsafe { libc::geteuid() } && meta.mode() & 0o077 == 0,
        "engagement directory must be private and owned by the current user"
    );
    if writer {
        dir.try_lock()
    } else {
        dir.try_lock_shared()
    }
    .context("engagement is busy; retry after the current operation completes")?;
    Ok(dir)
}

#[cfg(target_os = "linux")]
pub(crate) fn locked_root(directory: &File) -> Result<PathBuf> {
    Ok(PathBuf::from(format!(
        "/proc/self/fd/{}",
        directory.as_raw_fd()
    )))
}

#[cfg(target_os = "macos")]
pub(crate) fn locked_root(directory: &File) -> Result<PathBuf> {
    use std::ffi::{CStr, OsStr};
    let mut buffer = [0 as libc::c_char; libc::PATH_MAX as usize];
    if unsafe { libc::fcntl(directory.as_raw_fd(), libc::F_GETPATH, buffer.as_mut_ptr()) } == -1 {
        return Err(std::io::Error::last_os_error()).context("resolving locked directory");
    }
    let path = PathBuf::from(OsStr::from_bytes(
        unsafe { CStr::from_ptr(buffer.as_ptr()) }.to_bytes(),
    ));
    let actual = path.symlink_metadata()?;
    let locked = directory.metadata()?;
    ensure!(
        actual.dev() == locked.dev() && actual.ino() == locked.ino(),
        "engagement path changed"
    );
    Ok(path)
}

pub(crate) fn regular(path: &Path) -> Result<File> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)?;
    ensure!(file.metadata()?.is_file(), "expected a regular file");
    Ok(file)
}

pub(crate) fn is_link(meta: &Metadata) -> bool {
    meta.file_type().is_symlink()
}

/// Resolve each untrusted component relative to a pinned directory handle.
pub(crate) fn child_file(root: &Path, dirs: &[&str], name: &str) -> Result<File> {
    use std::os::fd::FromRawFd;
    let flags = libc::O_RDONLY | libc::O_NOFOLLOW | libc::O_CLOEXEC | libc::O_NONBLOCK;
    let mut dir = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
        .open(root)?;
    let open = |parent: &File, part: &str, mode| -> Result<File> {
        let part = CString::new(part)?;
        let fd = unsafe { libc::openat(parent.as_raw_fd(), part.as_ptr(), mode) };
        if fd < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(unsafe { File::from_raw_fd(fd) })
    };
    for part in dirs {
        dir = open(&dir, part, flags | libc::O_DIRECTORY)?;
    }
    let file = open(&dir, name, flags)?;
    ensure!(
        file.metadata()?.is_file(),
        "expected a regular attachment file"
    );
    Ok(file)
}
