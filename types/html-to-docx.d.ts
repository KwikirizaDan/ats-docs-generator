declare module "html-to-docx" {
  interface HtmlToDocxOptions {
    title?: string;
    footer?: boolean;
    pageNumber?: boolean;
    font?: string;
    fontSize?: number;
    margins?: {
      top?: number;
      right?: number;
      bottom?: number;
      left?: number;
    };
    table?: {
      row?: {
        cantSplit?: boolean;
      };
    };
  }

  function htmlToDocx(
    htmlString: string,
    headerHTMLString?: string | null,
    options?: HtmlToDocxOptions,
  ): Promise<Buffer>;

  export default htmlToDocx;
}