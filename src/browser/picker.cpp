#include "awb/browser.hpp"

namespace awb
{
// 用途：使用浏览器原生InspectMode截获点击，避免网页事件先触发后才阻止；日期：2026-12-22。
Json Browser::PickerStart()
{
    if (recording_active_)
        throw Error("RECORDING_ACTIVE", "Stop recording before selecting an element");
    if (picker_active_)
        throw Error("PICKER_ACTIVE", "Read or stop the current picker first");
    const auto document = Document();
    Call("Overlay.enable");
    Call("Overlay.setInspectMode",
         {{"mode", "searchForNode"},
          {"highlightConfig",
           {{"showInfo", false}, {"contentColor", {{"r", 36}, {"g", 99}, {"b", 235}, {"a", 0.18}}}}}});
    picker_active_ = true;
    picker_node_ = 0;
    picker_page_ = active_page_;
    picker_loader_ = document.value("loaderId", "");
    return {{"state", "picking"},
            {"pageId", picker_page_},
            {"pageActionsDispatched", 0},
            {"scope", "main-document-and-open-shadow"}};
}
// 用途：先泵取选取事件再重新核对文档和节点，随后关闭拦截覆盖层；日期：2026-12-22。
Json Browser::PickerRead()
{
    if (!picker_active_)
        throw Error("PICKER_NOT_ACTIVE", "Start element selection first");
    const auto document = Document();
    if (active_page_ != picker_page_ || document.value("loaderId", "") != picker_loader_)
    {
        PickerStop();
        throw Error("PICKER_DOCUMENT_CHANGED", "Document changed; select again in the current document");
    }
    if (!picker_node_)
        return {{"state", "picking"}, {"pageId", picker_page_}, {"pageActionsDispatched", 0}};
    const int backend = picker_node_;
    PickerStop();
    Json value;
    try
    {
        value = DescribeElement(backend, true);
    }
    catch (const Error &error)
    {
        if (error.code == "STALE_ELEMENT_REFERENCE")
            throw Error("PICKER_ELEMENT_GONE", "Selected element was removed");
        if (error.code == "SHADOW_SCOPE_UNSUPPORTED")
            throw Error("PICKER_UNSUPPORTED_SCOPE", "Select a main document or open shadow element");
        throw;
    }
    if (value.at("candidates").empty())
        throw Error("PICKER_UNSUPPORTED_SCOPE", "No unique selector for picked target");
    const auto selector = value.at("candidates").front().get<std::string>();
    const auto inspected = Inspect(selector, false, value.at("shadowHostPath"));
    const auto ref = inspected.at("ref").get<std::string>();
    if (SavedReference(ref).backend_node != backend)
        throw Error("PICKER_ELEMENT_GONE", "Selected element was replaced");
    return {{"state", "picked"},
            {"pageId", picker_page_},
            {"selector", selector},
            {"candidates", value.at("candidates")},
            {"inspection", inspected},
            {"pageActionsDispatched", 0},
            {"scope", inspected.at("scope")},
            {"shadowHostPath", value.at("shadowHostPath")},
            {"ref", ref}};
}
// 用途：退出拦截模式并清除节点状态，不对业务页面重放选取手势；日期：2026-11-04。
Json Browser::PickerStop()
{
    if (picker_active_)
        Call("Overlay.setInspectMode", {{"mode", "none"}, {"highlightConfig", Json::object()}});
    picker_active_ = false;
    picker_node_ = 0;
    return {{"state", "stopped"}, {"pageActionsDispatched", 0}, {"replayedClicks", 0}};
}
} // namespace awb
