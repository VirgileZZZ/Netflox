// L'icone et le nom de l'exe, comme l'app d'avant: visibles dans
// l'explorateur, la barre des taches et le gestionnaire des taches.
fn main() {
    println!("cargo:rerun-if-changed=netflox.ico");
    let mut res = winresource::WindowsResource::new();
    res.set_icon("netflox.ico")
        .set("ProductName", "Netflox")
        .set("FileDescription", "Netflox")
        .set("CompanyName", "VirgileZZZ")
        .set("LegalCopyright", "VirgileZZZ");
    res.compile().expect("ressources de l'exe");
}
