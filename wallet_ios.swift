
// MARK: - RecodeGram: GRAM wallet (UIKit, synced with Android/Desktop card style).

private let rgWalletThemeColors: [UIColor] = [
    UIColor(red: 34.0 / 255.0, green: 154.0 / 255.0, blue: 240.0 / 255.0, alpha: 1.0),
    UIColor(red: 28.0 / 255.0, green: 36.0 / 255.0, blue: 48.0 / 255.0, alpha: 1.0),
    UIColor(red: 101.0 / 255.0, green: 73.0 / 255.0, blue: 217.0 / 255.0, alpha: 1.0),
    UIColor(red: 14.0 / 255.0, green: 144.0 / 255.0, blue: 104.0 / 255.0, alpha: 1.0),
    UIColor(red: 217.0 / 255.0, green: 106.0 / 255.0, blue: 43.0 / 255.0, alpha: 1.0),
    UIColor(red: 194.0 / 255.0, green: 59.0 / 255.0, blue: 85.0 / 255.0, alpha: 1.0),
    UIColor(red: 13.0 / 255.0, green: 128.0 / 255.0, blue: 148.0 / 255.0, alpha: 1.0),
    UIColor(red: 22.0 / 255.0, green: 32.0 / 255.0, blue: 74.0 / 255.0, alpha: 1.0),
    UIColor(red: 201.0 / 255.0, green: 68.0 / 255.0, blue: 134.0 / 255.0, alpha: 1.0),
    UIColor(red: 169.0 / 255.0, green: 122.0 / 255.0, blue: 18.0 / 255.0, alpha: 1.0),
]

private let rgWalletThemeNames: [String] = [
    "Голубая", "Тёмная", "Фиолетовая", "Изумрудная", "Закат",
    "Вишнёвая", "Океан", "Полночь", "Розовая", "Золотая",
]

private func rgFormatAmount(_ amount: Double) -> String {
    if amount <= 0.0 {
        return "0"
    }
    if abs(amount - amount.rounded()) < 1e-9 {
        return String(format: "%.0f", amount.rounded())
    }
    var text = String(format: "%.6f", amount)
    while text.hasSuffix("0") {
        text.removeLast()
    }
    if text.hasSuffix(".") {
        text.removeLast()
    }
    return text
}

private final class RGWalletCardView: UIView {
    let holderLabel = UILabel()
    let balanceLabel = UILabel()
    let captionLabel = UILabel()
    let accountLabel = UILabel()
    let codeLabel = UILabel()
    private let gramLabel = UILabel()
    private let circleFillA = CAShapeLayer()
    private let circleFillB = CAShapeLayer()
    private let circleStrokeA = CAShapeLayer()
    private let circleStrokeB = CAShapeLayer()

    var themeIndex: Int = 0 {
        didSet {
            self.applyTheme()
        }
    }

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.layer.cornerRadius = 22.0
        self.clipsToBounds = true

        self.circleFillA.fillColor = UIColor(white: 1.0, alpha: 0.065).cgColor
        self.circleFillA.strokeColor = UIColor.clear.cgColor
        self.circleFillB.fillColor = UIColor(white: 1.0, alpha: 0.05).cgColor
        self.circleFillB.strokeColor = UIColor.clear.cgColor
        self.circleStrokeA.fillColor = UIColor.clear.cgColor
        self.circleStrokeA.strokeColor = UIColor(white: 1.0, alpha: 0.09).cgColor
        self.circleStrokeB.fillColor = UIColor.clear.cgColor
        self.circleStrokeB.strokeColor = UIColor(white: 1.0, alpha: 0.055).cgColor
        self.layer.insertSublayer(self.circleFillA, at: 0)
        self.layer.insertSublayer(self.circleFillB, at: 0)
        self.layer.insertSublayer(self.circleStrokeA, at: 0)
        self.layer.insertSublayer(self.circleStrokeB, at: 0)

        self.gramLabel.text = "Gram"
        self.gramLabel.font = UIFont.systemFont(ofSize: 19.0, weight: .bold)
        self.gramLabel.textColor = .white
        self.addSubview(self.gramLabel)

        self.holderLabel.font = UIFont.systemFont(ofSize: 13.0, weight: .medium)
        self.holderLabel.textColor = UIColor(white: 1.0, alpha: 0.92)
        self.holderLabel.textAlignment = .right
        self.holderLabel.lineBreakMode = .byTruncatingTail
        self.addSubview(self.holderLabel)

        self.balanceLabel.textAlignment = .center
        self.balanceLabel.adjustsFontSizeToFitWidth = true
        self.balanceLabel.minimumScaleFactor = 0.55
        self.addSubview(self.balanceLabel)

        self.captionLabel.text = "Ваш баланс GRAM"
        self.captionLabel.font = UIFont.systemFont(ofSize: 12.5, weight: .medium)
        self.captionLabel.textColor = UIColor(white: 1.0, alpha: 0.78)
        self.captionLabel.textAlignment = .center
        self.addSubview(self.captionLabel)

        self.codeLabel.font = UIFont.monospacedSystemFont(ofSize: 9.0, weight: .medium)
        self.codeLabel.textColor = UIColor(white: 1.0, alpha: 0.28)
        self.codeLabel.numberOfLines = 1
        self.codeLabel.transform = CGAffineTransform(rotationAngle: -CGFloat.pi / 2.0)
        self.addSubview(self.codeLabel)

        self.accountLabel.font = UIFont.monospacedSystemFont(ofSize: 11.5, weight: .regular)
        self.accountLabel.textColor = UIColor(white: 1.0, alpha: 0.62)
        self.accountLabel.textAlignment = .center
        self.accountLabel.lineBreakMode = .byTruncatingMiddle
        self.addSubview(self.accountLabel)

        self.applyTheme()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func applyTheme() {
        let index = max(0, min(rgWalletThemeColors.count - 1, self.themeIndex))
        self.backgroundColor = rgWalletThemeColors[index]
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let width = self.bounds.width
        let height = self.bounds.height
        let side = min(width, height)
        self.circleFillA.path = UIBezierPath(ovalIn: CGRect(x: width - side * 0.5, y: -side * 0.5, width: side, height: side)).cgPath
        self.circleFillB.path = UIBezierPath(ovalIn: CGRect(x: -side * 0.39, y: height - side * 0.39, width: side * 0.78, height: side * 0.78)).cgPath
        self.circleStrokeA.lineWidth = side * 0.13
        self.circleStrokeB.lineWidth = side * 0.09
        self.circleStrokeA.path = UIBezierPath(ovalIn: CGRect(x: width - side * 0.36, y: -side * 0.36, width: side * 0.72, height: side * 0.72)).cgPath
        self.circleStrokeB.path = UIBezierPath(ovalIn: CGRect(x: width - side * 0.61, y: -side * 0.61, width: side * 1.22, height: side * 1.22)).cgPath

        self.gramLabel.frame = CGRect(x: 18.0, y: 14.0, width: 110.0, height: 24.0)
        self.holderLabel.frame = CGRect(x: max(128.0, width - 168.0), y: 16.0, width: max(20.0, width - 186.0), height: 22.0)
        let balanceY = height * 0.29
        self.balanceLabel.frame = CGRect(x: 16.0, y: balanceY, width: width - 32.0, height: 44.0)
        self.captionLabel.frame = CGRect(x: 16.0, y: balanceY + 43.0, width: width - 32.0, height: 18.0)

        self.codeLabel.bounds = CGRect(x: 0.0, y: 0.0, width: min(180.0, height * 0.52), height: 14.0)
        self.codeLabel.center = CGPoint(x: 15.0, y: height - 52.0)
        self.accountLabel.frame = CGRect(x: 26.0, y: height - 31.0, width: width - 52.0, height: 16.0)
    }
}

private final class RGWalletViewController: UIViewController {
    private let userId: Int64
    private let baseURL = "https://recodegram.dpdns.org"
    private let walletKey = "RG-WALLET-7f3c9a21-6b4e-4d8a-9c02-51e8af7bd430"

    private let scrollView = UIScrollView()
    private let contentStack = UIStackView()
    private let cardView = RGWalletCardView()
    private let addressLabel = UILabel()
    private let copyButton = UIButton(type: .system)
    private let themeButton = UIButton(type: .system)
    private let topupButton = UIButton(type: .system)
    private let sendButton = UIButton(type: .system)
    private let txTitleLabel = UILabel()
    private let transactionsStack = UIStackView()
    private let nftTitleLabel = UILabel()
    private let nftScrollView = UIScrollView()
    private let nftStack = UIStackView()
    private let loadingContainer = UIView()
    private let activity = UIActivityIndicatorView(style: .medium)
    private let statusLabel = UILabel()

    private var wallet: [String: Any] = [:]
    private var cardStyle: [String: Any] = [:]
    private var address = ""

    init(userId: Int64) {
        self.userId = userId
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        self.title = "GRAM"
        self.view.backgroundColor = .systemGroupedBackground
        self.navigationItem.leftBarButtonItem = UIBarButtonItem(title: "Закрыть", style: .plain, target: self, action: #selector(self.closeTapped))
        self.navigationItem.rightBarButtonItem = UIBarButtonItem(title: "Обновить", style: .plain, target: self, action: #selector(self.refreshTapped))

        self.scrollView.translatesAutoresizingMaskIntoConstraints = false
        self.scrollView.alwaysBounceVertical = true
        self.view.addSubview(self.scrollView)

        self.contentStack.axis = .vertical
        self.contentStack.spacing = 14.0
        self.contentStack.translatesAutoresizingMaskIntoConstraints = false
        self.scrollView.addSubview(self.contentStack)

        NSLayoutConstraint.activate([
            self.scrollView.topAnchor.constraint(equalTo: self.view.safeAreaLayoutGuide.topAnchor),
            self.scrollView.leadingAnchor.constraint(equalTo: self.view.leadingAnchor),
            self.scrollView.trailingAnchor.constraint(equalTo: self.view.trailingAnchor),
            self.scrollView.bottomAnchor.constraint(equalTo: self.view.bottomAnchor),
            self.contentStack.topAnchor.constraint(equalTo: self.scrollView.contentLayoutGuide.topAnchor, constant: 14.0),
            self.contentStack.bottomAnchor.constraint(equalTo: self.scrollView.contentLayoutGuide.bottomAnchor, constant: -20.0),
            self.contentStack.leadingAnchor.constraint(equalTo: self.scrollView.contentLayoutGuide.leadingAnchor, constant: 16.0),
            self.contentStack.trailingAnchor.constraint(equalTo: self.scrollView.contentLayoutGuide.trailingAnchor, constant: -16.0),
            self.contentStack.widthAnchor.constraint(equalTo: self.scrollView.frameLayoutGuide.widthAnchor, constant: -32.0),
        ])

        self.cardView.translatesAutoresizingMaskIntoConstraints = false
        self.cardView.heightAnchor.constraint(equalToConstant: 198.0).isActive = true
        self.cardView.isUserInteractionEnabled = true
        self.cardView.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.copyTapped)))
        self.contentStack.addArrangedSubview(self.cardView)

        self.configurePill(self.topupButton, title: "Пополнить", primary: true)
        self.topupButton.addTarget(self, action: #selector(self.topupTapped), for: .touchUpInside)
        self.configurePill(self.sendButton, title: "Отправить", primary: true)
        self.sendButton.addTarget(self, action: #selector(self.sendTapped), for: .touchUpInside)
        let actionsRow = UIStackView(arrangedSubviews: [self.topupButton, self.sendButton])
        actionsRow.axis = .horizontal
        actionsRow.spacing = 10.0
        actionsRow.distribution = .fillEqually
        self.contentStack.addArrangedSubview(actionsRow)

        self.configurePill(self.themeButton, title: "Изменить карточку", primary: false)
        self.themeButton.addTarget(self, action: #selector(self.themeTapped), for: .touchUpInside)
        self.themeButton.heightAnchor.constraint(equalToConstant: 42.0).isActive = true
        self.contentStack.addArrangedSubview(self.themeButton)

        let accountCard = UIView()
        accountCard.backgroundColor = .secondarySystemBackground
        accountCard.layer.cornerRadius = 16.0
        let accountTitle = UILabel()
        accountTitle.text = "Счёт"
        accountTitle.font = UIFont.systemFont(ofSize: 12.5, weight: .semibold)
        accountTitle.textColor = .secondaryLabel
        self.addressLabel.font = UIFont.monospacedSystemFont(ofSize: 12.5, weight: .regular)
        self.addressLabel.textColor = .label
        self.addressLabel.lineBreakMode = .byTruncatingMiddle
        self.addressLabel.numberOfLines = 1
        let accountTextStack = UIStackView(arrangedSubviews: [accountTitle, self.addressLabel])
        accountTextStack.axis = .vertical
        accountTextStack.spacing = 3.0
        self.copyButton.setTitle("Копировать", for: .normal)
        self.copyButton.titleLabel?.font = UIFont.systemFont(ofSize: 13.0, weight: .semibold)
        self.copyButton.addTarget(self, action: #selector(self.copyTapped), for: .touchUpInside)
        self.copyButton.setContentHuggingPriority(.required, for: .horizontal)
        self.copyButton.setContentCompressionResistancePriority(.required, for: .horizontal)
        let accountRow = UIStackView(arrangedSubviews: [accountTextStack, self.copyButton])
        accountRow.axis = .horizontal
        accountRow.alignment = .center
        accountRow.spacing = 10.0
        accountRow.translatesAutoresizingMaskIntoConstraints = false
        accountCard.addSubview(accountRow)
        NSLayoutConstraint.activate([
            accountRow.topAnchor.constraint(equalTo: accountCard.topAnchor, constant: 12.0),
            accountRow.bottomAnchor.constraint(equalTo: accountCard.bottomAnchor, constant: -12.0),
            accountRow.leadingAnchor.constraint(equalTo: accountCard.leadingAnchor, constant: 14.0),
            accountRow.trailingAnchor.constraint(equalTo: accountCard.trailingAnchor, constant: -14.0),
        ])
        self.contentStack.addArrangedSubview(accountCard)

        self.loadingContainer.translatesAutoresizingMaskIntoConstraints = false
        self.loadingContainer.heightAnchor.constraint(equalToConstant: 42.0).isActive = true
        self.activity.translatesAutoresizingMaskIntoConstraints = false
        self.loadingContainer.addSubview(self.activity)
        NSLayoutConstraint.activate([
            self.activity.centerXAnchor.constraint(equalTo: self.loadingContainer.centerXAnchor),
            self.activity.centerYAnchor.constraint(equalTo: self.loadingContainer.centerYAnchor),
        ])
        self.loadingContainer.isHidden = true
        self.contentStack.addArrangedSubview(self.loadingContainer)

        self.statusLabel.font = UIFont.systemFont(ofSize: 14.0, weight: .medium)
        self.statusLabel.textColor = .secondaryLabel
        self.statusLabel.textAlignment = .center
        self.statusLabel.numberOfLines = 0
        self.statusLabel.isHidden = true
        self.contentStack.addArrangedSubview(self.statusLabel)

        self.txTitleLabel.font = UIFont.systemFont(ofSize: 17.0, weight: .bold)
        self.txTitleLabel.textColor = .label
        self.txTitleLabel.text = "Транзакции"
        self.contentStack.addArrangedSubview(self.txTitleLabel)

        self.transactionsStack.axis = .vertical
        self.transactionsStack.spacing = 8.0
        self.contentStack.addArrangedSubview(self.transactionsStack)

        self.nftTitleLabel.font = UIFont.systemFont(ofSize: 17.0, weight: .bold)
        self.nftTitleLabel.textColor = .label
        self.nftTitleLabel.text = "NFT в кошельке"
        self.nftTitleLabel.isHidden = true
        self.contentStack.addArrangedSubview(self.nftTitleLabel)

        self.nftScrollView.showsHorizontalScrollIndicator = false
        self.nftScrollView.translatesAutoresizingMaskIntoConstraints = false
        self.nftScrollView.heightAnchor.constraint(equalToConstant: 154.0).isActive = true
        self.nftStack.axis = .horizontal
        self.nftStack.spacing = 10.0
        self.nftStack.alignment = .top
        self.nftStack.translatesAutoresizingMaskIntoConstraints = false
        self.nftScrollView.addSubview(self.nftStack)
        NSLayoutConstraint.activate([
            self.nftStack.topAnchor.constraint(equalTo: self.nftScrollView.contentLayoutGuide.topAnchor),
            self.nftStack.bottomAnchor.constraint(equalTo: self.nftScrollView.contentLayoutGuide.bottomAnchor),
            self.nftStack.leadingAnchor.constraint(equalTo: self.nftScrollView.contentLayoutGuide.leadingAnchor),
            self.nftStack.trailingAnchor.constraint(equalTo: self.nftScrollView.contentLayoutGuide.trailingAnchor),
            self.nftStack.heightAnchor.constraint(equalTo: self.nftScrollView.frameLayoutGuide.heightAnchor),
        ])
        self.nftScrollView.isHidden = true
        self.contentStack.addArrangedSubview(self.nftScrollView)

        self.fetchWallet()
    }

    private func configurePill(_ button: UIButton, title: String, primary: Bool) {
        button.translatesAutoresizingMaskIntoConstraints = false
        button.setTitle(title, for: .normal)
        button.titleLabel?.font = UIFont.systemFont(ofSize: 15.0, weight: .semibold)
        button.setTitleColor(primary ? UIColor.white : UIColor.systemBlue, for: .normal)
        button.backgroundColor = primary
            ? UIColor(red: 34.0 / 255.0, green: 154.0 / 255.0, blue: 240.0 / 255.0, alpha: 1.0)
            : UIColor.systemBlue.withAlphaComponent(0.13)
        button.layer.cornerRadius = primary ? 23.0 : 21.0
        button.clipsToBounds = true
        if primary {
            button.heightAnchor.constraint(equalToConstant: 46.0).isActive = true
        }
    }

    @objc private func closeTapped() {
        self.dismiss(animated: true)
    }

    @objc private func refreshTapped() {
        self.fetchWallet()
    }

    @objc private func copyTapped() {
        guard !self.address.isEmpty else {
            return
        }
        UIPasteboard.general.string = self.address
        self.copyButton.setTitle("Скопировано", for: .normal)
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in
            self?.copyButton.setTitle("Копировать", for: .normal)
        }
    }

    @objc private func topupTapped() {
        let alert = UIAlertController(title: "Пополнить GRAM", message: "Введите сумму пополнения", preferredStyle: .alert)
        alert.addTextField { field in
            field.placeholder = "Сумма в GRAM"
            field.keyboardType = .decimalPad
        }
        alert.addAction(UIAlertAction(title: "Отмена", style: .cancel))
        let confirm = UIAlertAction(title: "Пополнить", style: .default) { [weak self, weak alert] _ in
            guard let self else {
                return
            }
            let raw = alert?.textFields?.first?.text?.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: ",", with: ".") ?? ""
            guard let amount = Double(raw), amount > 0.0 else {
                self.rgShowMessage("Введите сумму")
                return
            }
            self.setLoading(true, error: nil)
            self.rgPost("/api/wallet/topup", body: ["user_id": self.userId, "amount": amount]) { [weak self] error in
                guard let self else {
                    return
                }
                if let error = error {
                    self.setLoading(false, error: error)
                    self.rgShowMessage(error)
                } else {
                    self.fetchWallet()
                }
            }
        }
        alert.addAction(confirm)
        alert.preferredAction = confirm
        self.present(alert, animated: true)
    }

    @objc private func sendTapped() {
        let alert = UIAlertController(title: "Отправить GRAM", message: "Получатель (@username или адрес) и сумма", preferredStyle: .alert)
        alert.addTextField { field in
            field.placeholder = "@username или адрес"
            field.autocapitalizationType = .none
            field.autocorrectionType = .no
        }
        alert.addTextField { field in
            field.placeholder = "Сумма в GRAM"
            field.keyboardType = .decimalPad
        }
        alert.addAction(UIAlertAction(title: "Отмена", style: .cancel))
        let confirm = UIAlertAction(title: "Отправить", style: .default) { [weak self, weak alert] _ in
            guard let self else {
                return
            }
            let recipient = alert?.textFields?.first?.text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let raw = alert?.textFields?.last?.text?.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: ",", with: ".") ?? ""
            guard !recipient.isEmpty else {
                self.rgShowMessage("Укажите получателя")
                return
            }
            guard let amount = Double(raw), amount > 0.0 else {
                self.rgShowMessage("Введите сумму")
                return
            }
            self.setLoading(true, error: nil)
            self.rgPost("/api/wallet/transfer", body: ["user_id": self.userId, "amount": amount, "recipient": recipient]) { [weak self] error in
                guard let self else {
                    return
                }
                if let error = error {
                    self.setLoading(false, error: error)
                    self.rgShowMessage(error)
                } else {
                    self.fetchWallet()
                }
            }
        }
        alert.addAction(confirm)
        alert.preferredAction = confirm
        self.present(alert, animated: true)
    }

    @objc private func themeTapped() {
        let sheet = UIAlertController(title: "Тема карточки GRAM", message: nil, preferredStyle: .actionSheet)
        if let popover = sheet.popoverPresentationController {
            popover.sourceView = self.themeButton
            popover.sourceRect = self.themeButton.bounds
        }
        let current = (self.cardStyle["theme"] as? NSNumber)?.intValue ?? 0
        for (index, name) in rgWalletThemeNames.enumerated() {
            let title = index == current ? "✓ \(name)" : name
            sheet.addAction(UIAlertAction(title: title, style: .default) { [weak self] _ in
                self?.selectTheme(index)
            })
        }
        sheet.addAction(UIAlertAction(title: "Отмена", style: .cancel))
        self.present(sheet, animated: true)
    }

    private func selectTheme(_ index: Int) {
        var style: [String: Any] = [:]
        for (key, value) in self.cardStyle {
            if value is String || value is NSNumber {
                style[key] = value
            } else if let stickers = value as? [[String: Any]] {
                style[key] = stickers
            }
        }
        style["theme"] = index
        self.cardStyle = style
        self.cardView.themeIndex = index
        self.rgPost("/api/wallet/card", body: ["user_id": self.userId, "style": style]) { [weak self] error in
            guard let self else {
                return
            }
            if let error = error {
                self.rgShowMessage(error)
            } else {
                self.fetchWallet()
            }
        }
    }

    private func rgShowMessage(_ text: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self else {
                return
            }
            let alert = UIAlertController(title: "GRAM", message: text, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "Ок", style: .default))
            if self.presentedViewController == nil {
                self.present(alert, animated: true)
            }
        }
    }

    private func setLoading(_ loading: Bool, error: String?) {
        self.loadingContainer.isHidden = !loading
        if loading {
            self.activity.startAnimating()
        } else {
            self.activity.stopAnimating()
        }
        self.statusLabel.isHidden = error == nil
        self.statusLabel.text = error
    }

    private func fetchWallet() {
        self.setLoading(true, error: nil)
        guard let url = URL(string: self.baseURL + "/api/wallet?user_id=\(self.userId)") else {
            self.setLoading(false, error: "Некорректный адрес")
            return
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = 20.0
        request.setValue(self.walletKey, forHTTPHeaderField: "X-RG-Wallet-Key")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        URLSession.shared.dataTask(with: request) { [weak self] data, _, error in
            DispatchQueue.main.async {
                guard let self else {
                    return
                }
                if let error = error {
                    self.setLoading(false, error: "Ошибка сети: \(error.localizedDescription)")
                    return
                }
                guard let data = data,
                      let object = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
                    self.setLoading(false, error: "Некорректный ответ сервера")
                    return
                }
                if let serverError = object["error"] as? String, !serverError.isEmpty {
                    self.setLoading(false, error: serverError)
                    return
                }
                self.wallet = object
                self.cardStyle = object["cardStyle"] as? [String: Any] ?? [:]
                self.address = object["address"] as? String ?? ""
                self.setLoading(false, error: nil)
                self.render()
            }
        }.resume()
    }

    private func rgPost(_ path: String, body: [String: Any], completion: @escaping (String?) -> Void) {
        guard let url = URL(string: self.baseURL + path) else {
            completion("Некорректный адрес")
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = 20.0
        request.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
        request.setValue(self.walletKey, forHTTPHeaderField: "X-RG-Wallet-Key")
        request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        URLSession.shared.dataTask(with: request) { data, _, error in
            var resultError: String?
            if let error = error {
                resultError = "Ошибка сети: \(error.localizedDescription)"
            } else if let data = data,
                      let object = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] {
                if let serverError = object["error"] as? String, !serverError.isEmpty {
                    resultError = serverError
                }
            } else {
                resultError = "Некорректный ответ сервера"
            }
            DispatchQueue.main.async {
                completion(resultError)
            }
        }.resume()
    }

    private func render() {
        let balance = (self.wallet["balance"] as? NSNumber)?.doubleValue ?? 0.0
        let holderRaw = (self.cardStyle["holder"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        self.cardView.holderLabel.text = holderRaw.isEmpty ? "RecodeGram" : holderRaw
        let theme = max(0, min(rgWalletThemeColors.count - 1, (self.cardStyle["theme"] as? NSNumber)?.intValue ?? 0))
        self.cardView.themeIndex = theme

        let amountText = NSMutableAttributedString(string: rgFormatAmount(balance), attributes: [
            .font: UIFont.systemFont(ofSize: 36.0, weight: .bold),
            .foregroundColor: UIColor.white,
        ])
        amountText.append(NSAttributedString(string: " GRAM", attributes: [
            .font: UIFont.systemFont(ofSize: 15.0, weight: .semibold),
            .foregroundColor: UIColor(white: 1.0, alpha: 0.86),
        ]))
        self.cardView.balanceLabel.attributedText = amountText
        let codeRaw = (self.cardStyle["verticalCode"] as? String) ?? ""
        self.cardView.codeLabel.text = codeRaw.isEmpty
            ? "GRAMS • RECODEGRAM • DIAMOND • WALLET • GRAM • "
            : codeRaw
        self.addressLabel.text = self.address.isEmpty ? "—" : self.address
        self.cardView.accountLabel.text = self.address.isEmpty ? "Счёт недоступен" : self.address

        self.rebuildTransactions()
        self.rebuildNfts()
    }

    private func clearStack(_ stack: UIStackView) {
        for view in stack.arrangedSubviews {
            stack.removeArrangedSubview(view)
            view.removeFromSuperview()
        }
    }

    private func rebuildTransactions() {
        self.clearStack(self.transactionsStack)
        let transactions = self.wallet["transactions"] as? [[String: Any]] ?? []
        self.txTitleLabel.text = transactions.isEmpty ? "Транзакции" : "Транзакции · \(transactions.count)"
        if transactions.isEmpty {
            let container = UIView()
            container.backgroundColor = .secondarySystemBackground
            container.layer.cornerRadius = 14.0
            let empty = UILabel()
            empty.text = "Пока нет операций"
            empty.font = UIFont.systemFont(ofSize: 14.0, weight: .regular)
            empty.textColor = .secondaryLabel
            empty.textAlignment = .center
            empty.translatesAutoresizingMaskIntoConstraints = false
            container.addSubview(empty)
            NSLayoutConstraint.activate([
                empty.topAnchor.constraint(equalTo: container.topAnchor, constant: 18.0),
                empty.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -18.0),
                empty.leadingAnchor.constraint(equalTo: container.leadingAnchor, constant: 12.0),
                empty.trailingAnchor.constraint(equalTo: container.trailingAnchor, constant: -12.0),
            ])
            self.transactionsStack.addArrangedSubview(container)
            return
        }
        for transaction in transactions.prefix(60) {
            self.transactionsStack.addArrangedSubview(self.makeTransactionRow(transaction))
        }
    }

    private func makeTransactionRow(_ transaction: [String: Any]) -> UIView {
        let incoming = (transaction["direction"] as? String) == "in"
        let peer = (transaction["peer"] as? String) ?? ""
        let typeLabel = (transaction["typeLabel"] as? String) ?? ""
        let amount = (transaction["amount"] as? NSNumber)?.doubleValue ?? 0.0
        let date = (transaction["date"] as? NSNumber)?.int64Value ?? 0

        let row = UIView()
        row.backgroundColor = .secondarySystemBackground
        row.layer.cornerRadius = 14.0

        let green = UIColor(red: 59.0 / 255.0, green: 158.0 / 255.0, blue: 92.0 / 255.0, alpha: 1.0)
        let red = UIColor(red: 229.0 / 255.0, green: 101.0 / 255.0, blue: 85.0 / 255.0, alpha: 1.0)
        let color = incoming ? green : red

        let badge = UILabel()
        badge.text = incoming ? "↓" : "↑"
        badge.font = UIFont.systemFont(ofSize: 18.0, weight: .bold)
        badge.textColor = color
        badge.textAlignment = .center
        badge.backgroundColor = color.withAlphaComponent(0.14)
        badge.layer.cornerRadius = 18.0
        badge.clipsToBounds = true
        badge.translatesAutoresizingMaskIntoConstraints = false

        let title = UILabel()
        let fallbackTitle = peer.isEmpty ? (typeLabel.isEmpty ? (incoming ? "Пополнение" : "Списание") : typeLabel) : peer
        title.text = fallbackTitle
        title.font = UIFont.systemFont(ofSize: 14.5, weight: .semibold)
        title.textColor = .label
        title.lineBreakMode = .byTruncatingMiddle

        var when = ""
        if date > 0 {
            let formatter = DateFormatter()
            formatter.locale = Locale(identifier: "ru_RU")
            formatter.dateFormat = "d MMM, HH:mm"
            when = formatter.string(from: Date(timeIntervalSince1970: TimeInterval(date)))
        }
        let subtitleText = [typeLabel, when].filter { !$0.isEmpty }.joined(separator: " · ")
        let subtitle = UILabel()
        subtitle.text = subtitleText
        subtitle.font = UIFont.systemFont(ofSize: 12.0, weight: .regular)
        subtitle.textColor = .secondaryLabel
        subtitle.lineBreakMode = .byTruncatingTail

        let titleStack = UIStackView(arrangedSubviews: [title, subtitle])
        titleStack.axis = .vertical
        titleStack.spacing = 2.0
        titleStack.translatesAutoresizingMaskIntoConstraints = false

        let amountLabel = UILabel()
        amountLabel.text = (incoming ? "+" : "−") + rgFormatAmount(amount) + " GRAM"
        amountLabel.font = UIFont.monospacedDigitSystemFont(ofSize: 14.5, weight: .semibold)
        amountLabel.textColor = color
        amountLabel.textAlignment = .right
        amountLabel.setContentHuggingPriority(.required, for: .horizontal)
        amountLabel.setContentCompressionResistancePriority(.required, for: .horizontal)
        amountLabel.translatesAutoresizingMaskIntoConstraints = false

        row.addSubview(badge)
        row.addSubview(titleStack)
        row.addSubview(amountLabel)
        NSLayoutConstraint.activate([
            badge.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 12.0),
            badge.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            badge.widthAnchor.constraint(equalToConstant: 36.0),
            badge.heightAnchor.constraint(equalToConstant: 36.0),
            row.heightAnchor.constraint(greaterThanOrEqualToConstant: 62.0),
            titleStack.leadingAnchor.constraint(equalTo: badge.trailingAnchor, constant: 11.0),
            titleStack.topAnchor.constraint(equalTo: row.topAnchor, constant: 10.0),
            titleStack.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -10.0),
            titleStack.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            amountLabel.leadingAnchor.constraint(greaterThanOrEqualTo: titleStack.trailingAnchor, constant: 8.0),
            amountLabel.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -12.0),
            amountLabel.centerYAnchor.constraint(equalTo: row.centerYAnchor),
        ])
        return row
    }

    private func rebuildNfts() {
        self.clearStack(self.nftStack)
        let owned = self.wallet["ownedNfts"] as? [[String: Any]] ?? []
        let inWallet = self.wallet["nfts"] as? [[String: Any]] ?? []
        let nfts = owned.isEmpty ? inWallet : owned
        self.nftTitleLabel.isHidden = nfts.isEmpty
        self.nftScrollView.isHidden = nfts.isEmpty
        self.nftTitleLabel.text = "NFT в кошельке · \(nfts.count)"
        for nft in nfts.prefix(12) {
            self.nftStack.addArrangedSubview(self.makeNftTile(nft))
        }
    }

    private func makeNftTile(_ nft: [String: Any]) -> UIView {
        let tile = UIView()
        tile.backgroundColor = .secondarySystemBackground
        tile.layer.cornerRadius = 14.0
        tile.clipsToBounds = true
        tile.translatesAutoresizingMaskIntoConstraints = false
        tile.widthAnchor.constraint(equalToConstant: 108.0).isActive = true
        tile.heightAnchor.constraint(equalToConstant: 150.0).isActive = true

        let imageView = UIImageView()
        imageView.contentMode = .scaleAspectFill
        imageView.clipsToBounds = true
        imageView.layer.cornerRadius = 9.0
        imageView.backgroundColor = UIColor.systemBlue.withAlphaComponent(0.10)
        imageView.translatesAutoresizingMaskIntoConstraints = false
        imageView.heightAnchor.constraint(equalToConstant: 82.0).isActive = true

        let title = UILabel()
        title.text = ((nft["title"] as? String)?.isEmpty == false ? (nft["title"] as? String) : ((nft["collection"] as? String) ?? "NFT"))
        title.font = UIFont.systemFont(ofSize: 12.0, weight: .semibold)
        title.textColor = .label
        title.numberOfLines = 2
        title.lineBreakMode = .byTruncatingTail

        let subtitle = UILabel()
        let collection = (nft["collection"] as? String) ?? ""
        let inWallet = (nft["inWallet"] as? Bool) ?? (((nft["slot"] as? NSNumber)?.intValue ?? 0) > 0)
        subtitle.text = inWallet ? (collection.isEmpty ? "В кошельке" : "\(collection) · в кошельке") : collection
        subtitle.font = UIFont.systemFont(ofSize: 10.5, weight: .regular)
        subtitle.textColor = inWallet ? UIColor.systemGreen : .secondaryLabel
        subtitle.lineBreakMode = .byTruncatingTail

        let stack = UIStackView(arrangedSubviews: [imageView, title, subtitle])
        stack.axis = .vertical
        stack.spacing = 4.0
        stack.translatesAutoresizingMaskIntoConstraints = false
        tile.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: tile.topAnchor, constant: 7.0),
            stack.leadingAnchor.constraint(equalTo: tile.leadingAnchor, constant: 7.0),
            stack.trailingAnchor.constraint(equalTo: tile.trailingAnchor, constant: -7.0),
            stack.bottomAnchor.constraint(lessThanOrEqualTo: tile.bottomAnchor, constant: -6.0),
        ])

        if let raw = nft["image"] as? String, !raw.isEmpty {
            let urlString = raw.hasPrefix("http") ? raw : (self.baseURL + (raw.hasPrefix("/") ? raw : "/" + raw))
            if let url = URL(string: urlString) {
                var request = URLRequest(url: url)
                request.timeoutInterval = 12.0
                request.setValue(self.walletKey, forHTTPHeaderField: "X-RG-Wallet-Key")
                URLSession.shared.dataTask(with: request) { data, _, _ in
                    guard let data = data, let image = UIImage(data: data) else {
                        return
                    }
                    DispatchQueue.main.async {
                        imageView.image = image
                    }
                }.resume()
            }
        }
        return tile
    }
}
