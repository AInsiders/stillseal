/* Starts the portable Stillseal runtime with its folder as the working directory. */
#define WIN32_LEAN_AND_MEAN
#include <stdio.h>
#include <windows.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, LPWSTR command, int show) {
    wchar_t directory[32768];
    wchar_t interpreter[32768];
    wchar_t parameters[32768];
    DWORD length;
    wchar_t *slash;
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    (void)instance;
    (void)previous;
    (void)command;
    (void)show;

    length = GetModuleFileNameW(NULL, directory, 32768);
    if (!length || length >= 32768) return 1;
    slash = wcsrchr(directory, L'\\');
    if (!slash) return 1;
    *slash = 0;
    if (_snwprintf(interpreter, 32768, L"%s\\pythonw.exe", directory) < 0) return 1;
    if (_snwprintf(parameters, 32768, L"\"%s\" -B -m stillseal", interpreter) < 0) return 1;
    ZeroMemory(&startup, sizeof(startup));
    startup.cb = sizeof(startup);
    if (!CreateProcessW(interpreter, parameters, NULL, NULL, FALSE, 0, NULL, directory, &startup, &process)) {
        MessageBoxW(NULL, L"Stillseal could not start its local runtime.", L"Stillseal", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
