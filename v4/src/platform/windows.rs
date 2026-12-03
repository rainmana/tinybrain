//! Keep a no-delete-share handle to the directory and serialize participating
//! processes by its volume/file identity. Windows releases both handles on exit.
use anyhow::{Context, Result, ensure};
use std::{
    ffi::{OsStr, OsString, c_void},
    fs::{File, Metadata, OpenOptions},
    io,
    mem::size_of,
    os::windows::{
        ffi::{OsStrExt, OsStringExt},
        fs::{MetadataExt, OpenOptionsExt},
        io::{AsRawHandle, FromRawHandle, OwnedHandle},
    },
    path::{Path, PathBuf},
    ptr::{addr_of, null, null_mut},
};
use windows_sys::Win32::{
    Foundation::{
        ERROR_ALREADY_EXISTS, ERROR_INSUFFICIENT_BUFFER, GetLastError, LocalFree, SetLastError,
    },
    Security::{Authorization::*, *},
    Storage::FileSystem::*,
    System::{
        SystemServices::ACCESS_ALLOWED_ACE_TYPE,
        Threading::{CreateMutexW, GetCurrentProcess, OpenProcessToken},
    },
};

fn wide(s: &OsStr) -> Result<Vec<u16>> {
    let mut w: Vec<u16> = s.encode_wide().collect();
    ensure!(!w.contains(&0), "unexpected NUL in Windows path");
    w.push(0);
    Ok(w)
}

fn checked(ok: i32) -> io::Result<()> {
    if ok == 0 {
        Err(io::Error::last_os_error())
    } else {
        Ok(())
    }
}

// Security APIs return descriptors and SID strings in LocalAlloc buffers.
struct Local(*mut c_void);
impl Drop for Local {
    fn drop(&mut self) {
        unsafe {
            LocalFree(self.0);
        }
    }
}

struct User(Vec<usize>);
impl User {
    fn current() -> Result<Self> {
        unsafe {
            let mut handle = null_mut();
            checked(OpenProcessToken(
                GetCurrentProcess(),
                TOKEN_QUERY,
                &mut handle,
            ))?;
            let token = OwnedHandle::from_raw_handle(handle);
            let mut size = 0;
            GetTokenInformation(token.as_raw_handle(), TokenUser, null_mut(), 0, &mut size);
            ensure!(
                GetLastError() == ERROR_INSUFFICIENT_BUFFER
                    && size as usize >= size_of::<TOKEN_USER>(),
                "cannot read Windows token size"
            );
            let mut data = vec![0usize; (size as usize).div_ceil(size_of::<usize>())];
            checked(GetTokenInformation(
                token.as_raw_handle(),
                TokenUser,
                data.as_mut_ptr().cast(),
                size,
                &mut size,
            ))?;
            Ok(Self(data))
        }
    }
    fn sid(&self) -> PSID {
        unsafe { (*self.0.as_ptr().cast::<TOKEN_USER>()).User.Sid }
    }
    fn sid_text(&self) -> Result<String> {
        unsafe {
            let mut ptr = null_mut();
            checked(ConvertSidToStringSidW(self.sid(), &mut ptr))?;
            let _owned = Local(ptr.cast());
            let mut len = 0;
            while *ptr.add(len) != 0 {
                len += 1;
            }
            Ok(String::from_utf16(std::slice::from_raw_parts(ptr, len))?)
        }
    }
}

pub(crate) struct Stage {
    root: PathBuf,
    _scratch: tempfile::TempDir,
}
impl Stage {
    pub(crate) fn path(&self) -> &Path {
        &self.root
    }
}

pub(crate) fn stage(parent: &Path, prefix: &str) -> Result<Stage> {
    let scratch = tempfile::Builder::new().prefix(prefix).tempdir_in(parent)?;
    let root = scratch.path().join("private");
    let raw_path = wide(root.as_os_str())?;
    let sid = User::current()?.sid_text()?;
    let sddl = wide(OsStr::new(&format!(
        "O:{sid}D:P(A;OICI;FA;;;{sid})(A;OICI;FA;;;SY)"
    )))?;
    unsafe {
        let mut sd = null_mut();
        checked(ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl.as_ptr(),
            SDDL_REVISION_1,
            &mut sd,
            null_mut(),
        ))?;
        let _owned = Local(sd);
        let attrs = SECURITY_ATTRIBUTES {
            nLength: size_of::<SECURITY_ATTRIBUTES>() as u32,
            lpSecurityDescriptor: sd,
            bInheritHandle: 0,
        };
        checked(CreateDirectoryW(raw_path.as_ptr(), &attrs))?;
    }
    Ok(Stage {
        root,
        _scratch: scratch,
    })
}

pub(crate) fn install_new(from: &Path, to: &Path) -> Result<()> {
    let from = wide(from.as_os_str())?;
    let to = wide(to.as_os_str())?;
    // With no REPLACE_EXISTING flag, even an empty destination is preserved.
    checked(unsafe { MoveFileExW(from.as_ptr(), to.as_ptr(), MOVEFILE_WRITE_THROUGH) })
        .context("publishing new directory")
}

fn require_private(file: &File) -> Result<()> {
    let user = User::current()?;
    unsafe {
        let mut owner = null_mut();
        let mut acl = null_mut();
        let mut sd = null_mut();
        let code = GetSecurityInfo(
            file.as_raw_handle(),
            SE_FILE_OBJECT,
            OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION,
            &mut owner,
            null_mut(),
            &mut acl,
            null_mut(),
            &mut sd,
        );
        if code != 0 {
            return Err(io::Error::from_raw_os_error(code as i32))
                .context("reading directory security");
        }
        let _owned = Local(sd);
        ensure!(
            !owner.is_null() && EqualSid(owner, user.sid()) != 0 && !acl.is_null(),
            "engagement directory must be private and owned by the current user"
        );
        for index in 0..(*acl).AceCount {
            let mut ace = null_mut();
            checked(GetAce(acl, index.into(), &mut ace))?;
            ensure!(
                (*ace.cast::<ACE_HEADER>()).AceType as u32 == ACCESS_ALLOWED_ACE_TYPE,
                "engagement directory must have a private user and SYSTEM ACL"
            );
            let sid = addr_of!((*ace.cast::<ACCESS_ALLOWED_ACE>()).SidStart)
                .cast_mut()
                .cast();
            ensure!(
                EqualSid(sid, user.sid()) != 0 || IsWellKnownSid(sid, WinLocalSystemSid) != 0,
                "engagement directory must be private"
            );
        }
    }
    Ok(())
}

/// Resolve the checked handle itself, including when the supplied path uses
/// an ancestor junction. Keep its no-delete-share handle open until close.
fn directory_path(file: &File) -> Result<PathBuf> {
    let handle = file.as_raw_handle();
    let flags = FILE_NAME_NORMALIZED | VOLUME_NAME_DOS;
    let capacity = unsafe { GetFinalPathNameByHandleW(handle, null_mut(), 0, flags) };
    if capacity == 0 {
        return Err(io::Error::last_os_error()).context("resolving engagement directory");
    }
    let mut buffer = vec![0u16; capacity as usize];
    let count = unsafe { GetFinalPathNameByHandleW(handle, buffer.as_mut_ptr(), capacity, flags) };
    if count == 0 {
        return Err(io::Error::last_os_error()).context("reading engagement path");
    }
    ensure!(count < capacity, "engagement directory path changed");
    Ok(PathBuf::from(OsString::from_wide(
        &buffer[..count as usize],
    )))
}

pub(crate) struct Guard {
    path: PathBuf,
    _directory: File,
    _mutex: OwnedHandle,
}
pub(crate) fn lock_engagement(path: &Path, _writer: bool) -> Result<Guard> {
    let directory = OpenOptions::new()
        .access_mode(FILE_READ_ATTRIBUTES | READ_CONTROL)
        .share_mode(FILE_SHARE_READ | FILE_SHARE_WRITE)
        .custom_flags(FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT)
        .open(path)?;
    let meta = directory.metadata()?;
    ensure!(
        meta.is_dir() && !is_link(&meta),
        "expected an engagement directory"
    );
    require_private(&directory)?;
    let path = directory_path(&directory)?;
    unsafe {
        let mut info = BY_HANDLE_FILE_INFORMATION::default();
        checked(GetFileInformationByHandle(
            directory.as_raw_handle(),
            &mut info,
        ))?;
        let name = format!(
            r"Global\Tinybrain-v4-{:08x}-{:08x}{:08x}",
            info.dwVolumeSerialNumber, info.nFileIndexHigh, info.nFileIndexLow
        );
        let name = wide(OsStr::new(&name))?;
        SetLastError(0);
        // Object existence is the lock. Ownership is independent of Tokio worker threads.
        let handle = CreateMutexW(null(), 0, name.as_ptr());
        let status = GetLastError();
        if handle.is_null() {
            return Err(io::Error::from_raw_os_error(status as i32))
                .context("creating engagement lock");
        }
        let mutex = OwnedHandle::from_raw_handle(handle);
        ensure!(
            status != ERROR_ALREADY_EXISTS,
            "engagement is busy; retry after the current operation completes"
        );
        Ok(Guard {
            path,
            _directory: directory,
            _mutex: mutex,
        })
    }
}
pub(crate) fn locked_root(guard: &Guard) -> Result<PathBuf> {
    Ok(guard.path.clone())
}

pub(crate) fn is_link(meta: &Metadata) -> bool {
    meta.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0
}
pub(crate) fn regular(path: &Path) -> Result<File> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
        .open(path)?;
    let meta = file.metadata()?;
    ensure!(meta.is_file() && !is_link(&meta), "expected a regular file");
    Ok(file)
}

/// Hold every checked directory without delete sharing until the leaf is open.
pub(crate) fn child_file(root: &Path, dirs: &[&str], name: &str) -> Result<File> {
    let mut path = root.to_path_buf();
    let mut guards = Vec::new();
    for part in std::iter::once(None).chain(dirs.iter().map(Some)) {
        if let Some(part) = part {
            path.push(part);
        }
        let dir = OpenOptions::new()
            .access_mode(FILE_READ_ATTRIBUTES)
            .share_mode(FILE_SHARE_READ | FILE_SHARE_WRITE)
            .custom_flags(FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT)
            .open(&path)?;
        let meta = dir.metadata()?;
        ensure!(
            meta.is_dir() && !is_link(&meta),
            "invalid attachment directory"
        );
        path = directory_path(&dir)?;
        guards.push(dir);
    }
    regular(&path.join(name))
}
