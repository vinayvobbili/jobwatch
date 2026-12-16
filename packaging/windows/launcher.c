/* jobwatch.exe and jobwatch-background.exe: the Windows app's two programs (scripts/build_windows.py builds both
 * from this file with the Visual C++ compiler, MODE set to "open" or "background").
 *
 * Each starts the app's own Python, python\pythonw.exe beside it, as `pythonw -m jobwatch.winapp MODE`, and exits:
 * jobwatch/winapp.py does the work. A Store package's Start menu entry and startup task name an executable and no
 * arguments, which is why these exist. No console window: the GUI subsystem, and pythonw. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

#ifndef MODE
#define MODE L"open"
#endif

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmdline, int show)
{
    wchar_t dir[MAX_PATH], python[MAX_PATH], line[3 * MAX_PATH];
    STARTUPINFOW si = {sizeof si};
    PROCESS_INFORMATION pi;
    DWORD n = GetModuleFileNameW(NULL, dir, MAX_PATH);
    wchar_t *slash;

    (void)inst; (void)prev; (void)cmdline; (void)show;
    if (n == 0 || n >= MAX_PATH || !(slash = wcsrchr(dir, L'\\')))
        return 1;
    *slash = L'\0';
    if (swprintf(python, MAX_PATH, L"%ls\\python\\pythonw.exe", dir) < 0)
        return 1;
    if (swprintf(line, 3 * MAX_PATH, L"\"%ls\" -m jobwatch.winapp %ls", python, MODE) < 0)
        return 1;
    if (!CreateProcessW(python, line, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"jobwatch could not start its Python (python\\pythonw.exe is missing or blocked). "
                    L"Reinstalling jobwatch puts it back.", L"jobwatch", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
