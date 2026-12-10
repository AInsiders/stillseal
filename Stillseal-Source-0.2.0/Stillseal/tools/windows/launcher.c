#include <winsock2.h>
#include <windows.h>
#include <shellapi.h>
#include <initguid.h>
#include <fwpmu.h>
#include <sddl.h>
#include <wchar.h>
#include "wfp_constants.h"

static const GUID group = {0x5099363e, 0xcbbd, 0x4fde, {0xbb,0xdb,0x83,0x61,0x2a,0xe8,0x53,0xd1}};
static const wchar_t *const images[] = {
    L"Stillseal.exe", L"python.exe", L"pythonw.exe",
    L"bin\\stillseal-engine.exe", L"Lib\\site-packages\\PySide6\\QtWebEngineProcess.exe"
};
static const GUID *const layers[] = {
    &FWPM_LAYER_ALE_AUTH_CONNECT_V4, &FWPM_LAYER_ALE_AUTH_CONNECT_V6,
    &FWPM_LAYER_ALE_AUTH_RECV_ACCEPT_V4, &FWPM_LAYER_ALE_AUTH_RECV_ACCEPT_V6,
    &FWPM_LAYER_ALE_AUTH_LISTEN_V4, &FWPM_LAYER_ALE_AUTH_LISTEN_V6
};

static BOOL same_filter(const FWPM_FILTER0 *f, const FWP_BYTE_BLOB *id, const GUID *layer) {
    if (!f || f->action.type != FWP_ACTION_BLOCK || !(f->flags & FWPM_FILTER_FLAG_PERSISTENT) ||
        (f->flags & FWPM_FILTER_FLAG_DISABLED) || !IsEqualGUID(&f->layerKey, layer) ||
        !IsEqualGUID(&f->subLayerKey, &group) || f->numFilterConditions != 1) return FALSE;
    const FWPM_FILTER_CONDITION0 *c = f->filterCondition;
    if (!c || c->matchType != FWP_MATCH_EQUAL || !IsEqualGUID(&c->fieldKey, &FWPM_CONDITION_ALE_APP_ID) ||
        c->conditionValue.type != FWP_BYTE_BLOB_TYPE || !c->conditionValue.byteBlob) return FALSE;
    const FWP_BYTE_BLOB *actual = c->conditionValue.byteBlob;
    return actual->size == id->size && !memcmp(actual->data, id->data, id->size);
}

static DWORD network_policy(const wchar_t *root, int mode) {
    HANDLE engine = NULL;
    PSECURITY_DESCRIPTOR read_access = NULL;
    DWORD error = FwpmEngineOpen0(NULL, RPC_C_AUTHN_WINNT, NULL, NULL, &engine);
    if (error) return error;
    if (mode == 1 && !ConvertStringSecurityDescriptorToSecurityDescriptorW(
            L"D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GR;;;AU)", SDDL_REVISION_1, &read_access, NULL)) {
        error = GetLastError();
        goto done;
    }
    if (mode) {
        error = FwpmTransactionBegin0(engine, 0);
        if (error) goto done;
    }
    if (mode == 1) {
        FWPM_SUBLAYER0 sub = {0};
        sub.subLayerKey = group;
        sub.displayData.name = L"Stillseal offline";
        sub.flags = FWPM_SUBLAYER_FLAG_PERSISTENT;
        sub.weight = 0xfff0;
        error = FwpmSubLayerAdd0(engine, &sub, read_access);
        if (error == (DWORD)FWP_E_ALREADY_EXISTS) error = 0;
    }
    for (unsigned i = 0; i < ARRAYSIZE(images) && !error; i++) {
        FWP_BYTE_BLOB *id = NULL;
        if (mode != -1) {
            wchar_t path[32768];
            int n = swprintf(path, ARRAYSIZE(path), L"%ls\\%ls", root, images[i]);
            if (n < 0 || n >= (int)ARRAYSIZE(path)) { error = ERROR_FILENAME_EXCED_RANGE; break; }
            error = FwpmGetAppIdFromFileName0(path, &id);
        }
        for (unsigned j = 0; j < ARRAYSIZE(layers) && !error; j++) {
            GUID key = group;
            key.Data1 += 1 + i * 16 + j;
            if (mode) {
                error = FwpmFilterDeleteByKey0(engine, &key);
                if (error == (DWORD)FWP_E_FILTER_NOT_FOUND) error = 0;
                if (error || mode == -1) continue;
                FWPM_FILTER_CONDITION0 condition = {0};
                condition.fieldKey = FWPM_CONDITION_ALE_APP_ID;
                condition.matchType = FWP_MATCH_EQUAL;
                condition.conditionValue.type = FWP_BYTE_BLOB_TYPE;
                condition.conditionValue.byteBlob = id;
                FWPM_FILTER0 filter = {0};
                filter.filterKey = key;
                filter.displayData.name = L"Block Stillseal network access";
                filter.flags = FWPM_FILTER_FLAG_PERSISTENT;
                filter.layerKey = *layers[j];
                filter.subLayerKey = group;
                filter.action.type = FWP_ACTION_BLOCK;
                filter.weight.type = FWP_EMPTY;
                filter.numFilterConditions = 1;
                filter.filterCondition = &condition;
                error = FwpmFilterAdd0(engine, &filter, read_access, NULL);
            } else {
                FWPM_FILTER0 *filter = NULL;
                error = FwpmFilterGetByKey0(engine, &key, &filter);
                if (!error && !same_filter(filter, id, layers[j])) error = ERROR_INVALID_DATA;
                if (filter) FwpmFreeMemory0((void **)&filter);
            }
        }
        if (id) FwpmFreeMemory0((void **)&id);
    }
    if (mode == -1 && !error) {
        error = FwpmSubLayerDeleteByKey0(engine, &group);
        if (error == (DWORD)FWP_E_SUBLAYER_NOT_FOUND) error = 0;
    }
    if (mode) {
        if (error) FwpmTransactionAbort0(engine);
        else error = FwpmTransactionCommit0(engine);
    }
done:
    if (read_access) LocalFree(read_access);
    FwpmEngineClose0(engine);
    return error;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, LPWSTR command, int show) {
    (void)instance; (void)previous; (void)command; (void)show;
    wchar_t root[32768];
    DWORD length = GetModuleFileNameW(NULL, root, ARRAYSIZE(root));
    if (!length || length >= ARRAYSIZE(root)) return 1;
    wchar_t *slash = wcsrchr(root, L'\\');
    if (!slash) return 1;
    *slash = 0;
    int argc;
    LPWSTR *args = CommandLineToArgvW(GetCommandLineW(), &argc);
    int mode = 0;
    if (args && argc == 2) {
        if (!wcscmp(args[1], L"--install-isolation")) mode = 1;
        if (!wcscmp(args[1], L"--remove-isolation")) mode = -1;
    }
    if (args) LocalFree(args);
    DWORD error = network_policy(root, mode);
    if (mode) return error ? 1 : 0;
    if (error) {
        MessageBoxW(NULL, L"Stillseal could not verify its offline filters. Repair the installation and check the Base Filtering Engine service.",
                    L"Stillseal could not start", MB_OK | MB_ICONERROR);
        return 1;
    }
    wchar_t interpreter[32768], params[32768];
    int n = swprintf(interpreter, ARRAYSIZE(interpreter), L"%ls\\pythonw.exe", root);
    if (n < 0 || n >= (int)ARRAYSIZE(interpreter)) return 1;
    n = swprintf(params, ARRAYSIZE(params), L"\"%ls\" -B -m stillseal", interpreter);
    if (n < 0 || n >= (int)ARRAYSIZE(params)) return 1;
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(interpreter, params, NULL, NULL, FALSE, 0, NULL, root, &startup, &process)) {
        MessageBoxW(NULL, L"Stillseal's local runtime failed to start.", L"Stillseal", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
